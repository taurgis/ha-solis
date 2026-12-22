"""Explicit import of leftover ``solis`` entries onto ``ha_solis``."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.config_entries import ConfigEntryState, UnknownEntry
from homeassistant.const import EntityStateAttribute
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir

from .conftest import entry_data, entry_options
from .flow_helpers import import_legacy, pick
from custom_components.ha_solis.const import CONF_IMPORT_FROM, DOMAIN, LEGACY_DOMAIN
from custom_components.ha_solis.import_legacy import (
    ISSUE_IMPORT,
    _async_unload_if_loaded,
    _rekey_entities,
    async_finish_import,
    classify_legacy_entry,
    convert_legacy_entry,
    entry_label,
    importable_entries,
    imported_unique_id,
)
from custom_components.ha_solis.migration import legacy_unique_id
from mock_soliscloud.catalog import KEY_ID, NORTH, NORTH_SERIAL, SECRET


def _ha_solis_entry(url: str, **kwargs: Any) -> MockConfigEntry:
    return MockConfigEntry(
        domain=LEGACY_DOMAIN,
        title="North Roof",
        data=entry_data(url, [NORTH]),
        options=entry_options(),
        version=3,
        unique_id=KEY_ID,
        **kwargs,
    )


def _sensor_entry(url: str) -> MockConfigEntry:
    return MockConfigEntry(
        domain=LEGACY_DOMAIN,
        title="Roof",
        data={
            "portal_domain": url,
            "portal_key_id": KEY_ID,
            "portal_secret": SECRET,
            "portal_plant_id": NORTH,
            "name": "Roof",
            "refresh_ok": 180,
        },
        version=1,
        unique_id=NORTH,
    )


def _registry_rows(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    *,
    unique_id: str | None = None,
    identifier: str | None = None,
) -> tuple[str, str, str, str]:
    """Seed the North Roof inverter the mock SolisCloud actually reports."""
    devices = dr.async_get(hass)
    device = devices.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(LEGACY_DOMAIN, identifier or f"inverter:{NORTH_SERIAL}")},
        name="Roof inverter",
        suggested_area="Attic",
    )
    devices.async_update_device(device.id, name_by_user="My inverter")
    registry = er.async_get(hass)
    row = registry.async_get_or_create(
        domain="sensor",
        platform=LEGACY_DOMAIN,
        unique_id=unique_id or f"{NORTH_SERIAL}_ac_power",
        suggested_object_id="roof_panel_power",
        config_entry=entry,
        device_id=device.id,
    )
    registry.async_update_entity(row.entity_id, name="Panel power")
    # A restart restores the last reading. The import must attach the live
    # entity to this same entity id so that history stays on it.
    hass.states.async_set(row.entity_id, "1100", {EntityStateAttribute.RESTORED: True})
    return device.id, row.entity_id, row.unique_id, row.id


def _assert_live_import(
    hass: HomeAssistant,
    *,
    device_id: str,
    entity_id: str,
    registry_id: str,
    entry_id: str,
    unique_id: str,
) -> None:
    """The imported row is the live mock reading, on the same entity and device."""
    registry = er.async_get(hass)
    row = registry.async_get(entity_id)
    assert row is not None
    assert row.id == registry_id
    assert row.entity_id == entity_id
    assert row.platform == DOMAIN
    assert row.unique_id == unique_id
    assert row.config_entry_id == entry_id
    assert row.name == "Panel power"
    assert row.device_id == device_id
    device = dr.async_get(hass).async_get(device_id)
    assert device is not None
    assert device.config_entry_id == entry_id
    assert (DOMAIN, f"inverter:{NORTH_SERIAL}") in device.identifiers
    assert device.name_by_user == "My inverter"
    state = hass.states.get(entity_id)
    assert state is not None
    assert float(state.state) == 1250


async def test_setup_does_not_import_leftover_solis_entries(
    hass: HomeAssistant, solis_server: tuple[Any, str]
) -> None:
    """A leftover solis entry stays put until the user starts the import."""
    _state, url = solis_server
    entry = _ha_solis_entry(url)
    entry.add_to_hass(hass)
    device_id, entity_id, unique_id, registry_id = _registry_rows(hass, entry)
    from custom_components.ha_solis import async_setup

    assert await async_setup(hass, {})
    await hass.async_block_till_done()
    assert hass.config_entries.async_get_entry(entry.entry_id) is entry
    assert entry.domain == LEGACY_DOMAIN
    registry = er.async_get(hass)
    row = registry.async_get(entity_id)
    assert row is not None
    assert row.id == registry_id
    assert row.platform == LEGACY_DOMAIN
    assert row.unique_id == unique_id
    assert dr.async_get(hass).async_get(device_id) is not None
    leftover = hass.states.get(entity_id)
    assert leftover is not None
    assert leftover.state == "1100"
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_IMPORT)
    assert issue is not None
    assert issue.is_fixable is False


async def test_import_aborts_when_nothing_to_import(hass: HomeAssistant) -> None:
    """The import menu item aborts when no old entry is stored."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await pick(hass, result["flow_id"], "import_legacy")
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "nothing_to_import"


async def test_import_previous_ha_solis_keeps_entity_ids(
    hass: HomeAssistant, solis_server: tuple[Any, str]
) -> None:
    """Importing ha-solis v0.7 re-keys platform and keeps entity and device customisations."""
    _state, url = solis_server
    old = _ha_solis_entry(url)
    old.add_to_hass(hass)
    device_id, entity_id, unique_id, registry_id = _registry_rows(hass, old)

    done = await import_legacy(hass)
    await hass.async_block_till_done()
    assert done["type"] is FlowResultType.CREATE_ENTRY
    new = done["result"]
    assert new.domain == DOMAIN
    assert new.unique_id == KEY_ID
    assert new.data["key_id"] == KEY_ID
    assert "import_from_entry_id" not in new.data
    assert hass.config_entries.async_get_entry(old.entry_id) is None
    _assert_live_import(
        hass,
        device_id=device_id,
        entity_id=entity_id,
        registry_id=registry_id,
        entry_id=new.entry_id,
        unique_id=unique_id,
    )
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_IMPORT) is None
    await hass.config_entries.async_reload(new.entry_id)
    await hass.async_block_till_done()
    _assert_live_import(
        hass,
        device_id=device_id,
        entity_id=entity_id,
        registry_id=registry_id,
        entry_id=new.entry_id,
        unique_id=unique_id,
    )


async def test_import_solis_sensor_keeps_history_ids(
    hass: HomeAssistant, solis_server: tuple[Any, str]
) -> None:
    """A solis-sensor entry is converted and its entity id stays the same."""
    _state, url = solis_server
    old = _sensor_entry(url)
    old.add_to_hass(hass)
    legacy_id = legacy_unique_id(NORTH_SERIAL, "Roof", "AC Output Total Power")
    device_id, entity_id, _unique, registry_id = _registry_rows(
        hass,
        old,
        unique_id=legacy_id,
        identifier=f"{NORTH_SERIAL}_SolisCloud",
    )

    done = await import_legacy(hass)
    await hass.async_block_till_done()
    new = done["result"]
    assert new.data["legacy_name"] == "Roof"
    assert new.data["station_ids"] == [NORTH]
    _assert_live_import(
        hass,
        device_id=device_id,
        entity_id=entity_id,
        registry_id=registry_id,
        entry_id=new.entry_id,
        unique_id=f"{NORTH_SERIAL}_ac_power",
    )
    assert er.async_get(hass).async_get_entity_id("sensor", DOMAIN, legacy_id) is None


async def test_import_cancel_leaves_the_old_entry(
    hass: HomeAssistant, solis_server: tuple[Any, str]
) -> None:
    """Cancelling the confirm step changes nothing."""
    _state, url = solis_server
    old = _ha_solis_entry(url)
    old.add_to_hass(hass)
    _device_id, entity_id, _unique, _registry_id = _registry_rows(hass, old)
    done = await import_legacy(hass, confirm=False)
    assert done["type"] is FlowResultType.ABORT
    assert done["reason"] == "import_cancelled"
    assert hass.config_entries.async_get_entry(old.entry_id) is old
    assert old.domain == LEGACY_DOMAIN
    row = er.async_get(hass).async_get(entity_id)
    assert row is not None
    assert row.platform == LEGACY_DOMAIN
    leftover = hass.states.get(entity_id)
    assert leftover is not None
    assert leftover.state == "1100"


async def test_second_import_is_idempotent(
    hass: HomeAssistant, solis_server: tuple[Any, str]
) -> None:
    """A second import finds nothing left to move."""
    _state, url = solis_server
    old = _ha_solis_entry(url)
    old.add_to_hass(hass)
    device_id, entity_id, unique_id, registry_id = _registry_rows(hass, old)
    first = await import_legacy(hass)
    await hass.async_block_till_done()
    assert first["type"] is FlowResultType.CREATE_ENTRY
    _assert_live_import(
        hass,
        device_id=device_id,
        entity_id=entity_id,
        registry_id=registry_id,
        entry_id=first["result"].entry_id,
        unique_id=unique_id,
    )
    second = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    second = await pick(hass, second["flow_id"], "import_legacy")
    assert second["type"] is FlowResultType.ABORT
    assert second["reason"] == "nothing_to_import"
    _assert_live_import(
        hass,
        device_id=device_id,
        entity_id=entity_id,
        registry_id=registry_id,
        entry_id=first["result"].entry_id,
        unique_id=unique_id,
    )


async def test_import_picks_the_matching_inverter(
    hass: HomeAssistant, solis_server: tuple[Any, str]
) -> None:
    """Two leftover entries are listed so the user can match the inverter."""
    _state, url = solis_server
    first = _ha_solis_entry(url)
    first.add_to_hass(hass)
    second = MockConfigEntry(
        domain=LEGACY_DOMAIN,
        title="Barn",
        data={
            "source": "local",
            "logger_host": "10.0.0.8",
            "logger_serial": "55",
            "inverter_serial": "SN-BARN",
        },
        options=entry_options(),
        version=3,
        unique_id="55",
    )
    second.add_to_hass(hass)
    assert classify_legacy_entry(first) == "ha_solis"
    assert "SN-BARN" in entry_label(second)
    assert len(importable_entries(hass)) == 2

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await pick(hass, result["flow_id"], "import_legacy")
    assert result["step_id"] == "import_legacy"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"entry_id": first.entry_id}
    )
    assert result["step_id"] == "import_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"confirm": True})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert hass.config_entries.async_get_entry(first.entry_id) is None
    assert hass.config_entries.async_get_entry(second.entry_id) is second


async def test_import_confirm_aborts_when_the_chosen_entry_disappears(
    hass: HomeAssistant, solis_server: tuple[Any, str]
) -> None:
    """Confirm aborts if the chosen leftover entry is gone."""
    _state, url = solis_server
    old = _ha_solis_entry(url)
    old.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await pick(hass, result["flow_id"], "import_legacy")
    assert result["step_id"] == "import_confirm"
    await hass.config_entries.async_remove(old.entry_id)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"confirm": True})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "nothing_to_import"


async def test_unknown_legacy_shape_is_not_imported(hass: HomeAssistant) -> None:
    """An unrecognised solis entry is left alone."""
    entry = MockConfigEntry(domain=LEGACY_DOMAIN, data={"unrelated": True}, version=3)
    entry.add_to_hass(hass)
    assert classify_legacy_entry(entry) is None
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await pick(hass, result["flow_id"], "import_legacy")
    assert result["reason"] == "nothing_to_import"


async def test_ignored_legacy_entry_is_not_imported(hass: HomeAssistant) -> None:
    """An ignored leftover entry is not offered for import."""
    entry = MockConfigEntry(
        domain=LEGACY_DOMAIN,
        data={"key_id": KEY_ID, "api_url": "http://127.0.0.1", "station_ids": [NORTH]},
        version=3,
        source="ignore",
    )
    entry.add_to_hass(hass)
    assert classify_legacy_entry(entry) is None
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await pick(hass, result["flow_id"], "import_legacy")
    assert result["reason"] == "nothing_to_import"


async def test_import_rejects_an_unknown_picker_choice(
    hass: HomeAssistant, solis_server: tuple[Any, str]
) -> None:
    """A picker choice that disappeared before confirm aborts."""
    _state, url = solis_server
    first = _ha_solis_entry(url)
    first.add_to_hass(hass)
    second = MockConfigEntry(
        domain=LEGACY_DOMAIN,
        title="Barn",
        data={"source": "local", "logger_host": "10.0.0.8", "logger_serial": "55"},
        options=entry_options(),
        version=3,
        unique_id="55",
    )
    second.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await pick(hass, result["flow_id"], "import_legacy")
    assert result["step_id"] == "import_legacy"
    await hass.config_entries.async_remove(first.entry_id)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"entry_id": first.entry_id}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "nothing_to_import"
    assert hass.config_entries.async_get_entry(second.entry_id) is second


async def test_import_aborts_when_the_account_is_already_on_ha_solis(
    hass: HomeAssistant, solis_server: tuple[Any, str]
) -> None:
    """Import does not overwrite a ha_solis entry that already owns the unique id."""
    _state, url = solis_server
    old = _ha_solis_entry(url)
    old.add_to_hass(hass)
    current = MockConfigEntry(
        domain=DOMAIN,
        title="North Roof",
        data=entry_data(url, [NORTH]),
        options=entry_options(),
        version=3,
        unique_id=KEY_ID,
    )
    current.add_to_hass(hass)
    done = await import_legacy(hass)
    assert done["type"] is FlowResultType.ABORT
    assert done["reason"] == "already_configured"
    assert hass.config_entries.async_get_entry(old.entry_id) is old


async def test_interrupted_import_can_be_finished(
    hass: HomeAssistant, solis_server: tuple[Any, str]
) -> None:
    """A confirmed import that did not finish setup is completed on a second confirm."""
    _state, url = solis_server
    old = _ha_solis_entry(url)
    old.add_to_hass(hass)
    device_id, entity_id, unique_id, registry_id = _registry_rows(hass, old)
    pending = MockConfigEntry(
        domain=DOMAIN,
        title="North Roof",
        data={**entry_data(url, [NORTH]), CONF_IMPORT_FROM: old.entry_id},
        options=entry_options(),
        version=3,
        unique_id=KEY_ID,
    )
    pending.add_to_hass(hass)
    done = await import_legacy(hass)
    await hass.async_block_till_done()
    assert done["type"] is FlowResultType.ABORT
    assert done["reason"] == "import_finished"
    assert hass.config_entries.async_get_entry(old.entry_id) is None
    assert CONF_IMPORT_FROM not in pending.data
    _assert_live_import(
        hass,
        device_id=device_id,
        entity_id=entity_id,
        registry_id=registry_id,
        entry_id=pending.entry_id,
        unique_id=unique_id,
    )


async def test_finish_import_is_safe_when_the_old_entry_is_already_gone(
    hass: HomeAssistant, solis_server: tuple[Any, str]
) -> None:
    """A second finish call after the old entry is gone only strips the marker."""
    _state, url = solis_server
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**entry_data(url, [NORTH]), CONF_IMPORT_FROM: "missing-old"},
        options=entry_options(),
        version=3,
        unique_id=KEY_ID,
    )
    entry.add_to_hass(hass)
    await async_finish_import(hass, entry)
    assert CONF_IMPORT_FROM not in entry.data
    await async_finish_import(hass, entry)
    assert CONF_IMPORT_FROM not in entry.data


async def test_finish_import_leaves_a_non_solis_source(
    hass: HomeAssistant, solis_server: tuple[Any, str]
) -> None:
    """A marker that points at another domain is not removed."""
    _state, url = solis_server
    other = MockConfigEntry(domain=DOMAIN, data=entry_data(url), version=3, unique_id="other")
    other.add_to_hass(hass)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**entry_data(url, [NORTH]), CONF_IMPORT_FROM: other.entry_id},
        options=entry_options(),
        version=3,
        unique_id=KEY_ID,
    )
    entry.add_to_hass(hass)
    await async_finish_import(hass, entry)
    assert hass.config_entries.async_get_entry(other.entry_id) is other
    assert CONF_IMPORT_FROM not in entry.data


async def test_legacy_helpers_cover_labels_and_unique_ids(hass: HomeAssistant) -> None:
    """Labels and unique ids fall back when the entry has no serial or unique id."""
    sensor = MockConfigEntry(
        domain=LEGACY_DOMAIN,
        title="",
        data={"portal_plant_id": NORTH},
        version=1,
    )
    assert "solis-sensor" in entry_label(sensor)
    assert NORTH in entry_label(sensor)
    bare = MockConfigEntry(domain=LEGACY_DOMAIN, data={"key_id": KEY_ID}, version=2)
    assert imported_unique_id(bare) == KEY_ID
    empty = MockConfigEntry(domain=LEGACY_DOMAIN, data={}, version=3)
    empty.add_to_hass(hass)
    assert imported_unique_id(empty) == empty.entry_id
    assert classify_legacy_entry(MockConfigEntry(domain=LEGACY_DOMAIN, data={}, version=1)) == (
        "solis_sensor"
    )
    untitled = MockConfigEntry(
        domain=LEGACY_DOMAIN,
        title="",
        data={"key_id": KEY_ID},
        version=3,
    )
    assert entry_label(untitled) == "Solis (previous Solis)"
    v2 = MockConfigEntry(
        domain=LEGACY_DOMAIN,
        data={"key_id": KEY_ID, "api_url": "http://127.0.0.1", "station_ids": [NORTH]},
        options=entry_options(),
        version=2,
    )
    data, options, version, had_control = convert_legacy_entry(v2)
    assert version == 3
    assert data["source"] == "cloud"
    assert had_control is False
    assert options["scan_interval"] == 3600
    local = MockConfigEntry(
        domain=LEGACY_DOMAIN,
        title="Stick",
        data={"logger_host": "10.0.0.9", "inverter_serial": "SN-1"},
        version=3,
    )
    assert "SN-1" in entry_label(local)
    host_only = MockConfigEntry(
        domain=LEGACY_DOMAIN,
        title="Host",
        data={"logger_host": "10.0.0.9"},
        version=3,
    )
    assert "10.0.0.9" in entry_label(host_only)


async def test_device_move_on_home_assistant_before_2026_8(
    hass: HomeAssistant, solis_server: tuple[Any, str]
) -> None:
    """Older cores add the new entry to the device, then drop the old one."""
    _state, url = solis_server
    old = _ha_solis_entry(url)
    old.add_to_hass(hass)
    device_id, entity_id, unique_id, registry_id = _registry_rows(hass, old)
    with patch("custom_components.ha_solis.import_legacy.MAJOR_VERSION", 2025):
        with patch("custom_components.ha_solis.import_legacy.MINOR_VERSION", 10):
            done = await import_legacy(hass)
    await hass.async_block_till_done()
    assert done["type"] is FlowResultType.CREATE_ENTRY
    _assert_live_import(
        hass,
        device_id=device_id,
        entity_id=entity_id,
        registry_id=registry_id,
        entry_id=done["result"].entry_id,
        unique_id=unique_id,
    )


async def test_disabled_and_hidden_entity_state_survives_import(
    hass: HomeAssistant, solis_server: tuple[Any, str]
) -> None:
    """Custom entity id, disabled and hidden flags stay on the same registry row."""
    _state, url = solis_server
    old = _ha_solis_entry(url)
    old.add_to_hass(hass)
    registry = er.async_get(hass)
    row = registry.async_get_or_create(
        domain="sensor",
        platform=LEGACY_DOMAIN,
        unique_id=f"{NORTH_SERIAL}_energy_total",
        suggested_object_id="roof_energy",
        config_entry=old,
    )
    registry.async_update_entity(
        row.entity_id,
        disabled_by=er.RegistryEntryDisabler.USER,
        hidden_by=er.RegistryEntryHider.USER,
    )
    done = await import_legacy(hass)
    await hass.async_block_till_done()
    moved = registry.async_get(row.entity_id)
    assert moved is not None
    assert moved.entity_id == row.entity_id
    assert moved.platform == DOMAIN
    assert moved.disabled_by is er.RegistryEntryDisabler.USER
    assert moved.hidden_by is er.RegistryEntryHider.USER
    assert done["result"].entry_id == moved.config_entry_id


async def test_rekey_leaves_a_foreign_platform_row(
    hass: HomeAssistant, solis_server: tuple[Any, str]
) -> None:
    """An entity on the old entry from another platform is not rewritten."""
    _state, url = solis_server
    old = _ha_solis_entry(url)
    old.add_to_hass(hass)
    registry = er.async_get(hass)
    foreign = registry.async_get_or_create(
        domain="sensor",
        platform="template",
        unique_id="foreign-row",
        suggested_object_id="foreign_row",
        config_entry=old,
    )
    done = await import_legacy(hass)
    await hass.async_block_till_done()
    assert done["type"] is FlowResultType.CREATE_ENTRY
    leftover = registry.async_get(foreign.entity_id)
    assert leftover is None or leftover.platform == "template"


async def test_unload_ignores_an_entry_that_disappeared(hass: HomeAssistant) -> None:
    """Unload during import is safe when the old entry is already gone."""
    entry = MockConfigEntry(domain=LEGACY_DOMAIN, data={"key_id": KEY_ID}, version=3)
    entry.add_to_hass(hass)
    entry.mock_state(hass, ConfigEntryState.LOADED)
    with patch.object(
        hass.config_entries,
        "async_unload",
        AsyncMock(side_effect=UnknownEntry),
    ):
        await _async_unload_if_loaded(hass, entry)
    current = MockConfigEntry(domain=DOMAIN, data={}, version=3, unique_id="rekey")
    current.add_to_hass(hass)
    row = er.async_get(hass).async_get_or_create(
        domain="sensor",
        platform=DOMAIN,
        unique_id="already-moved",
        config_entry=current,
    )
    other = MockConfigEntry(domain=DOMAIN, data={}, version=3, unique_id="other")
    other.add_to_hass(hass)
    foreign = er.async_get(hass).async_get_or_create(
        domain="sensor",
        platform=DOMAIN,
        unique_id="other-row",
        config_entry=other,
    )
    _rekey_entities(hass, current.entry_id, current.entry_id)
    moved = er.async_get(hass).async_get(row.entity_id)
    assert moved is not None
    assert moved.platform == DOMAIN
    assert moved.config_entry_id == current.entry_id
    untouched = er.async_get(hass).async_get(foreign.entity_id)
    assert untouched is not None
    assert untouched.config_entry_id == other.entry_id
