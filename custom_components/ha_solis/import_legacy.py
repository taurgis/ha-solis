"""Import a previous Solis config entry onto the ha_solis domain.

Nothing in this module runs at startup on its own. The config flow starts an
import, the user confirms it, and setup of that new entry finishes the
registry re-key if the flow was interrupted. Entity ids stay the same so
recorder history, statistics, the Energy dashboard and automations keep
working.
"""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any, Literal

from homeassistant.config_entries import ConfigEntry, ConfigEntryState, UnknownEntry
from homeassistant.const import CONF_NAME, MAJOR_VERSION, MINOR_VERSION
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir

from .const import (
    CONF_API_URL,
    CONF_ENDPOINT_INTERVAL,
    CONF_IMPORT_FROM,
    CONF_INVERTER_SERIAL,
    CONF_KEY_ID,
    CONF_KEY_SECRET,
    CONF_LEGACY_NAME,
    CONF_LOGGER_HOST,
    CONF_LOGGER_SERIAL,
    CONF_REQUEST_TIMEOUT,
    CONF_SCAN_INTERVAL,
    CONF_SOURCE,
    CONF_STATION_IDS,
    CONF_TIME_ZONE,
    DEFAULT_API_URL,
    DEFAULT_ENDPOINT_INTERVAL,
    DEFAULT_REQUEST_TIMEOUT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    ISSUE_LEGACY_CONTROL,
    LEGACY_DOMAIN,
    SOURCE_CLOUD,
)

_LOGGER = logging.getLogger(__name__)

SOURCE_HA_SOLIS: Literal["ha_solis"] = "ha_solis"
SOURCE_SOLIS_SENSOR: Literal["solis_sensor"] = "solis_sensor"
ISSUE_IMPORT = "import_legacy"
CONF_LEGACY_CONTROL_PENDING = "legacy_control_pending"

_SENSOR_KEYS = ("portal_key_id", "portal_secret", "portal_domain", "portal_plant_id")
_HA_SOLIS_KEYS = (CONF_KEY_ID, CONF_LOGGER_HOST, CONF_SOURCE, "api_url", "station_ids")


def classify_legacy_entry(entry: ConfigEntry) -> str | None:
    """Return which product wrote ``entry``, or None when it is not importable."""
    if entry.domain != LEGACY_DOMAIN or entry.source == "ignore":
        return None
    data = entry.data
    if any(key in data for key in _SENSOR_KEYS):
        return SOURCE_SOLIS_SENSOR
    if any(key in data for key in _HA_SOLIS_KEYS):
        return SOURCE_HA_SOLIS
    if entry.version < 2:
        return SOURCE_SOLIS_SENSOR
    return None


def importable_entries(hass: HomeAssistant) -> list[ConfigEntry]:
    """Config entries still stored under the old ``solis`` domain."""
    found: list[ConfigEntry] = []
    for entry in hass.config_entries.async_entries(LEGACY_DOMAIN):
        if classify_legacy_entry(entry) is not None:
            found.append(entry)
    return found


def entry_label(entry: ConfigEntry) -> str:
    """Human label that matches the entry to its inverter or plant."""
    kind = classify_legacy_entry(entry)
    origin = "solis-sensor" if kind == SOURCE_SOLIS_SENSOR else "previous Solis"
    serial = str(
        entry.data.get(CONF_INVERTER_SERIAL) or entry.data.get(CONF_LOGGER_SERIAL) or ""
    ).strip()
    host = str(entry.data.get(CONF_LOGGER_HOST) or "").strip()
    plant = str(entry.data.get("portal_plant_id") or "").strip()
    detail = serial or host or plant or (entry.unique_id or "")
    title = entry.title or "Solis"
    if detail:
        return f"{title} ({origin}, {detail})"
    return f"{title} ({origin})"


def imported_unique_id(entry: ConfigEntry) -> str:
    """Keep the old unique id, or derive a stable one from the entry."""
    if entry.unique_id:
        return str(entry.unique_id)
    data = entry.data
    for key in (CONF_KEY_ID, "portal_key_id", CONF_LOGGER_SERIAL, CONF_INVERTER_SERIAL):
        value = str(data.get(key) or "").strip()
        if value:
            return value
    return entry.entry_id


def convert_legacy_entry(
    entry: ConfigEntry,
) -> tuple[dict[str, Any], dict[str, Any], int, bool]:
    """Return data, options, version and whether control was enabled."""
    kind = classify_legacy_entry(entry)
    if kind == SOURCE_SOLIS_SENSOR:
        data, options = migrate_entry_data(entry.data, entry.options)
        data[CONF_SOURCE] = SOURCE_CLOUD
        had_control = bool(entry.data.get("portal_control_api"))
        if had_control:
            data[CONF_LEGACY_CONTROL_PENDING] = True
        return data, options, 3, had_control
    data = {key: value for key, value in entry.data.items() if key != CONF_IMPORT_FROM}
    if int(entry.version) < 3:
        data[CONF_SOURCE] = data.get(CONF_SOURCE, SOURCE_CLOUD)
    options = dict(entry.options)
    return data, options, 3, False


def without_import_marker(data: Mapping[str, Any]) -> dict[str, Any]:
    """Drop the one-shot import markers from entry data."""
    return {
        key: value
        for key, value in data.items()
        if key not in {CONF_IMPORT_FROM, CONF_LEGACY_CONTROL_PENDING}
    }


async def async_finish_import(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Re-key registries onto ``entry`` and remove the old ``solis`` entry.

    Safe to call twice. The old entry is removed only after the new entry
    owns the entity and device rows.
    """
    old_id = str(entry.data.get(CONF_IMPORT_FROM) or "")
    if not old_id:
        return
    old = hass.config_entries.async_get_entry(old_id)
    if old is not None and old.domain == LEGACY_DOMAIN:
        await _async_unload_if_loaded(hass, old)
        # Entities must move to the new entry before the device does. Home
        # Assistant removes entity rows that still belong to the config entry a
        # device just left, and removing the old entry would then drop history.
        _rekey_entities(hass, old.entry_id, entry.entry_id)
        _rekey_devices(hass, old.entry_id, entry.entry_id)
        await hass.config_entries.async_remove(old.entry_id)
        _LOGGER.info("Imported Solis config entry %s onto %s", old_id, DOMAIN)
    elif old is not None:
        _LOGGER.warning("Import source %s is not a %s entry; leaving it", old_id, LEGACY_DOMAIN)
    pending_control = bool(entry.data.get(CONF_LEGACY_CONTROL_PENDING))
    hass.config_entries.async_update_entry(entry, data=without_import_marker(entry.data))
    if pending_control:
        ir.async_create_issue(
            hass,
            DOMAIN,
            f"{ISSUE_LEGACY_CONTROL}_{entry.entry_id}",
            is_fixable=False,
            is_persistent=True,
            learn_more_url=(
                "https://github.com/taurgis/ha-solis/blob/main/docs/troubleshooting.md"
                "#legacy-control"
            ),
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_LEGACY_CONTROL,
        )
    async_refresh_import_issue(hass)


async def _async_unload_if_loaded(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Unload a loaded legacy entry so its entities can change platform."""
    if entry.state in {ConfigEntryState.LOADED, ConfigEntryState.SETUP_RETRY}:
        try:
            await hass.config_entries.async_unload(entry.entry_id)
        except UnknownEntry:
            return


def _rekey_entities(hass: HomeAssistant, old_entry_id: str, new_entry_id: str) -> None:
    """Move entity rows to ha_solis without changing entity ids."""
    registry = er.async_get(hass)
    for entity in list(registry.entities.values()):
        if entity.config_entry_id != old_entry_id:
            continue
        if entity.platform not in {LEGACY_DOMAIN, DOMAIN}:
            continue
        registry.async_update_entity_platform(
            entity.entity_id,
            DOMAIN,
            new_config_entry_id=new_entry_id,
        )


def _rekey_devices(hass: HomeAssistant, old_entry_id: str, new_entry_id: str) -> None:
    """Move device rows and rewrite ``solis`` identifiers to ``ha_solis``."""
    registry = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(registry, old_entry_id):
        identifiers = {
            (DOMAIN if domain == LEGACY_DOMAIN else domain, value)
            for domain, value in device.identifiers
        }
        _move_device(registry, device.id, identifiers, old_entry_id, new_entry_id)


def _move_device(
    registry: dr.DeviceRegistry,
    device_id: str,
    identifiers: set[tuple[str, str]],
    old_entry_id: str,
    new_entry_id: str,
) -> None:
    """Keep area, names, disabled state and customisations on the same device."""
    if (MAJOR_VERSION, MINOR_VERSION) >= (2026, 8):
        registry.async_update_device(
            device_id,
            new_identifiers=identifiers,
            new_config_entry_id=new_entry_id,
        )
        return
    registry.async_update_device(
        device_id,
        new_identifiers=identifiers,
        add_config_entry_id=new_entry_id,
    )
    registry.async_update_device(device_id, remove_config_entry_id=old_entry_id)


def async_refresh_import_issue(hass: HomeAssistant) -> None:
    """Show a repair that only points at the import flow. Never migrates."""
    if importable_entries(hass):
        ir.async_create_issue(
            hass,
            DOMAIN,
            ISSUE_IMPORT,
            is_fixable=False,
            is_persistent=True,
            learn_more_url="https://solis.rhino-inquisitor.com/installation",
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_IMPORT,
        )
        return
    ir.async_delete_issue(hass, DOMAIN, ISSUE_IMPORT)


def migrate_entry_data(
    data: Mapping[str, Any], options: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Convert a solis-sensor 4.x config entry into this integration's shape."""
    station_id = data.get("portal_plant_id")
    station_ids = (
        [str(station_id)] if station_id not in (None, "") else list(data.get(CONF_STATION_IDS, []))
    )
    from .config_flow import _normalize_url

    new_data = {
        CONF_API_URL: _normalize_url(
            str(data.get("portal_domain") or data.get(CONF_API_URL) or DEFAULT_API_URL)
        ),
        CONF_KEY_ID: str(data.get("portal_key_id") or data.get(CONF_KEY_ID) or ""),
        CONF_KEY_SECRET: str(data.get("portal_secret") or data.get(CONF_KEY_SECRET) or ""),
        CONF_STATION_IDS: station_ids,
        CONF_LEGACY_NAME: str(data.get(CONF_NAME) or data.get(CONF_LEGACY_NAME) or "Solis"),
    }
    new_options = {
        CONF_SCAN_INTERVAL: int(
            data.get("refresh_ok") or options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        ),
        CONF_REQUEST_TIMEOUT: int(
            data.get("request_timeout")
            or options.get(CONF_REQUEST_TIMEOUT, DEFAULT_REQUEST_TIMEOUT)
        ),
        CONF_ENDPOINT_INTERVAL: float(
            options.get(CONF_ENDPOINT_INTERVAL, DEFAULT_ENDPOINT_INTERVAL)
        ),
        CONF_TIME_ZONE: str(options.get(CONF_TIME_ZONE, "")),
    }
    return new_data, new_options
