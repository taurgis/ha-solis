"""Coordinator failure, repair, and recovery behaviour."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import logging
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.ha_solis.const import DOMAIN
from custom_components.ha_solis.coordinator import SolisCoordinator
from custom_components.ha_solis.errors import (
    SolisAuthError,
    SolisClockError,
    SolisCloudError,
    SolisDataError,
    SolisServerError,
    SolisTimeoutError,
)
from custom_components.ha_solis.models import SolisSnapshot


class _Scripted:
    def __init__(self, results: list[object]) -> None:
        self._results = list(results)

    async def async_read(self) -> SolisSnapshot:
        item = self._results.pop(0)
        if isinstance(item, Exception):
            raise item
        assert isinstance(item, SolisSnapshot)
        return item


def _snapshot() -> SolisSnapshot:
    return SolisSnapshot(
        stations=(),
        inverters=(),
        alarms=(),
        collectors=(),
        epms=(),
        fetched_at=datetime.now(UTC),
        partial=False,
    )


def _entry(hass: HomeAssistant, scan: int = 120) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"api_url": "http://example", "key_id": "k", "key_secret": "s", "station_ids": []},
        options={"scan_interval": scan},
        version=2,
        unique_id="k",
    )
    entry.add_to_hass(hass)
    return entry


def _issue_keys(hass: HomeAssistant) -> set[str]:
    from homeassistant.helpers import issue_registry as ir

    return {issue_id for (_domain, issue_id) in ir.async_get(hass).issues}


async def test_scan_interval_comes_from_options(hass: HomeAssistant) -> None:
    """The coordinator polls at the configured interval."""
    entry = _entry(hass, 180)
    coordinator = SolisCoordinator(hass, entry, _Scripted([]))
    assert coordinator.update_interval == timedelta(seconds=180)


async def test_auth_starts_reauth_once_then_clears(hass: HomeAssistant) -> None:
    """A repeated auth failure does not stack reauth flows."""
    entry = _entry(hass)
    coordinator = SolisCoordinator(
        hass,
        entry,
        _Scripted([SolisAuthError("bad"), SolisAuthError("still bad"), _snapshot()]),
    )
    with pytest.raises(ConfigEntryAuthFailed) as first:
        await coordinator._async_update_data()
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()
    assert first.value.translation_key == "update_auth"
    # Home Assistant's reauth flow is the notice; there is no separate repair.
    assert not any(key.startswith("invalid_auth") for key in _issue_keys(hass))
    assert await coordinator._async_update_data()
    assert coordinator.auth_failed is False
    assert not any(key.startswith("invalid_auth") for key in _issue_keys(hass))


@pytest.mark.parametrize(
    ("error", "prefix"),
    [
        (SolisClockError("skew"), "clock_skew"),
        (SolisCloudError("no inverters returned"), "no_inverters"),
        (SolisCloudError("no stations returned for this account"), "no_inverters"),
    ],
)
async def test_repairs_for_clock_data_and_empty(
    hass: HomeAssistant, error: Exception, prefix: str
) -> None:
    """Clock, abnormal data, and an empty plant open a repair."""
    entry = _entry(hass)
    coordinator = SolisCoordinator(hass, entry, _Scripted([error]))
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    assert any(key.startswith(prefix) for key in _issue_keys(hass))


async def test_abnormal_data_fails_the_update_without_a_repair(hass: HomeAssistant) -> None:
    """Abnormal data has no step in Home Assistant, so it is a failed update only."""
    coordinator = SolisCoordinator(hass, _entry(hass), _Scripted([SolisDataError("bad data")]))
    with pytest.raises(UpdateFailed) as failed:
        await coordinator._async_update_data()
    assert failed.value.translation_key == "update_abnormal"
    assert not _issue_keys(hass)


async def test_timeout_and_generic_error_do_not_open_repairs(hass: HomeAssistant) -> None:
    """One timeout, with no snapshot yet, does not open an outage repair."""
    entry = _entry(hass)
    coordinator = SolisCoordinator(
        hass,
        entry,
        _Scripted([SolisTimeoutError("slow"), SolisCloudError("gateway")]),
    )
    with pytest.raises(UpdateFailed) as timeout:
        await coordinator._async_update_data()
    assert timeout.value.translation_key == "update_timeout"
    with pytest.raises(UpdateFailed) as generic:
        await coordinator._async_update_data()
    assert generic.value.translation_key == "update_failed"
    assert _issue_keys(hass) == set()


async def test_coordinator_logs_failure_and_recovery_once(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """The coordinator logs the first miss and the return, not every poll."""
    entry = _entry(hass)
    coordinator = SolisCoordinator(
        hass,
        entry,
        _Scripted([SolisTimeoutError("slow"), SolisTimeoutError("slow"), _snapshot()]),
    )
    with caplog.at_level(logging.INFO):
        await coordinator.async_refresh()
        await coordinator.async_refresh()
        await coordinator.async_refresh()
    failures = [
        record for record in caplog.records if "Error fetching ha_solis data" in record.message
    ]
    recovered = [record for record in caplog.records if "recovered" in record.message]
    assert len(failures) == 1
    assert len(recovered) == 1


async def test_server_error_after_success_does_not_reauth(hass: HomeAssistant) -> None:
    """A gateway failure is not an authentication failure."""
    entry = _entry(hass)
    good = _snapshot()
    coordinator = SolisCoordinator(hass, entry, _Scripted([good, SolisServerError("502")]))
    with patch.object(entry, "async_start_reauth") as start_reauth:
        assert await coordinator._async_update_data() is good
        held = await coordinator._async_update_data()
        start_reauth.assert_not_called()
    assert held.partial is True
    assert coordinator.auth_failed is False
    assert not any(key.startswith("invalid_auth") for key in _issue_keys(hass))


async def test_sustained_outage_repair_is_logged_once(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """A sustained outage is logged once, opens no repair, and recovery is logged."""
    entry = _entry(hass, scan=60)
    good = _snapshot()
    coordinator = SolisCoordinator(
        hass,
        entry,
        _Scripted(
            [
                good,
                SolisServerError("down"),
                SolisServerError("down"),
                SolisServerError("down"),
                good,
            ]
        ),
    )
    with caplog.at_level(logging.INFO):
        await coordinator._async_update_data()
        await coordinator._async_update_data()
        await coordinator._async_update_data()
        degraded = await coordinator._async_update_data()
        assert degraded.partial is True
        assert all(item.unreachable for item in degraded.inverters)
        assert not any(key.startswith("cloud_outage") for key in _issue_keys(hass))
        await coordinator._async_update_data()
    warnings = [record for record in caplog.records if "unreachable" in record.message]
    assert len(warnings) == 1
    assert any("reachable again" in record.message for record in caplog.records)
    assert coordinator.update_interval.total_seconds() == 60
    assert not any(key.startswith("cloud_outage") for key in _issue_keys(hass))


async def test_first_timeout_asks_for_a_later_retry(hass: HomeAssistant) -> None:
    """With nothing stored, a timeout fails the update and names a retry delay."""
    entry = _entry(hass, scan=120)
    coordinator = SolisCoordinator(hass, entry, _Scripted([SolisTimeoutError("slow")]))
    with pytest.raises(UpdateFailed) as raised:
        await coordinator._async_update_data()
    assert raised.value.translation_key == "update_timeout"
    assert raised.value.retry_after == 120


async def test_corrupt_store_does_not_block_the_failure(hass: HomeAssistant) -> None:
    """A stored snapshot that cannot be read is ignored."""
    entry = _entry(hass)
    coordinator = SolisCoordinator(hass, entry, _Scripted([SolisTimeoutError("slow")]))
    await coordinator._store.async_save({"stations": "nope"})
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


async def test_storage_failure_does_not_fail_a_good_poll(hass: HomeAssistant) -> None:
    """The poll still succeeds when the snapshot cannot be written."""
    entry = _entry(hass)
    good = _snapshot()
    coordinator = SolisCoordinator(hass, entry, _Scripted([good]))
    with patch.object(coordinator._store, "async_save", side_effect=OSError("disk")):
        assert await coordinator._async_update_data() is good


def _stored_snapshot() -> SolisSnapshot:
    from custom_components.ha_solis.models import InverterSnapshot

    now = datetime.now(UTC)
    inverter = InverterSnapshot(
        serial="SOLIS001",
        device_id="SOLIS001",
        station_id="local",
        name="SOLIS001",
        model="Solis 4G",
        product_model="1",
        hmi_version=None,
        state=1,
        ac_output_type=0,
        data_timestamp=now,
        collector_serial="1",
        ac_power_w=500.0,
        frequency_hz=50.0,
        temperature_c=None,
        energy_today_kwh=5.9,
        energy_month_kwh=30.0,
        energy_year_kwh=2690.0,
        energy_total_kwh=21970.0,
        battery_power_w=None,
        battery_soc=None,
        battery_soh=None,
        battery_voltage_v=None,
        battery_current_a=None,
        battery_charge_today_kwh=None,
        battery_discharge_today_kwh=None,
        battery_charge_total_kwh=None,
        battery_discharge_total_kwh=None,
        grid_power_w=None,
        consumption_power_w=None,
        force_charge_soc=None,
        force_discharge_soc=None,
        phases=(),
        strings=(),
        data_source="local",
    )
    return SolisSnapshot(
        stations=(),
        inverters=(inverter,),
        alarms=(),
        collectors=(),
        epms=(),
        fetched_at=now,
        partial=False,
        source="local",
    )


async def test_restart_while_offline_restores_stored_energy(hass: HomeAssistant) -> None:
    """A night-time restart publishes zero power and the stored lifetime total."""
    from custom_components.ha_solis.errors import SolisLoggerOffline

    entry = _entry(hass)
    first = SolisCoordinator(hass, entry, _Scripted([_stored_snapshot()]))
    await first._async_update_data()
    restarted = SolisCoordinator(hass, entry, _Scripted([SolisLoggerOffline("night")]))
    asleep = await restarted._async_update_data()
    assert asleep.source == "asleep"
    assert asleep.inverters[0].ac_power_w == 0
    assert asleep.inverters[0].energy_total_kwh == 21970


async def test_restart_while_gateway_is_down_holds_power(hass: HomeAssistant) -> None:
    """A down gateway after restart keeps the last power sample."""
    from custom_components.ha_solis.errors import SolisLoggerBusy

    entry = _entry(hass)
    first = SolisCoordinator(hass, entry, _Scripted([_stored_snapshot()]))
    await first._async_update_data()
    restarted = SolisCoordinator(
        hass, entry, _Scripted([SolisLoggerBusy("down", reason="gateway_down")])
    )
    held = await restarted._async_update_data()
    assert held.source == "degraded"
    assert held.inverters[0].ac_power_w == 500
    assert held.inverters[0].energy_total_kwh == 21970
