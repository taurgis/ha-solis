"""The Solis integration.

This is a rewrite of hultenvp/solis-sensor (Apache-2.0), not a GitHub fork.
The domain is ``ha_solis``. Previous ``solis`` entries are imported only when
the user starts and confirms that step in the config flow.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import (
    config_validation as cv,
    device_registry as dr,
    issue_registry as ir,
)
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SolisCloudClient
from .const import (
    CONF_API_URL,
    CONF_ENDPOINT_INTERVAL,
    CONF_INVERTER_SERIAL,
    CONF_KEY_ID,
    CONF_KEY_SECRET,
    CONF_LOGGER_FUNCTION,
    CONF_LOGGER_HOST,
    CONF_LOGGER_KIND,
    CONF_LOGGER_MAC,
    CONF_LOGGER_PASSWORD,
    CONF_LOGGER_PORT,
    CONF_LOGGER_PROTOCOL,
    CONF_LOGGER_SERIAL,
    CONF_REGISTER_MAP,
    CONF_REQUEST_TIMEOUT,
    CONF_SERIAL_UNSUPPORTED,
    CONF_SLAVE_ID,
    CONF_SOURCE,
    CONF_STATION_IDS,
    CONF_TIME_ZONE,
    DEFAULT_ENDPOINT_INTERVAL,
    DEFAULT_REQUEST_TIMEOUT,
    DOMAIN,
    ISSUE_LEGACY_CONTROL,
    LOCAL_REQUEST_GAP,
    LOCAL_STATION,
    LOCAL_TIMEOUT_CAP,
    LOGGER_SOLARMAN,
    LOGGER_WEB,
    POLL_REPAIRS,
    REGISTER_STRING,
    SOURCE_BOTH,
    SOURCE_CLOUD,
)
from .coordinator import LEARN_MORE, SolisCoordinator, snapshot_store
from .import_legacy import async_finish_import, async_refresh_import_issue, migrate_entry_data
from .local_transport import SolisLocalTransport, SolisPriorityTransport
from .loggers import kind_label
from .migration import (
    async_adopt_inverter_serial,
    async_migrate_devices,
    async_migrate_entity_ids,
    detach_device,
    device_for_identifier,
    legacy_name_from_entry,
)
from .transport import SolisCloudTransport
from .web_transport import SolisWebTransport

_LOGGER = logging.getLogger(__name__)

PLATFORMS: tuple[Platform, ...] = (Platform.SENSOR, Platform.BINARY_SENSOR)

type SolisConfigEntry = ConfigEntry[SolisCoordinator]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Point leftover ``solis`` entries at the import flow. Does not migrate."""
    del config
    async_refresh_import_issue(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SolisConfigEntry) -> bool:
    """Set up one Solis account, local logger first when it is configured."""
    await async_finish_import(hass, entry)
    transport = _build_transport(hass, entry)
    coordinator = SolisCoordinator(hass, entry, transport)
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        # Not ready, a rejected key or password (ConfigEntryAuthFailed passes
        # through the first refresh as is), or anything unexpected: no socket
        # may outlive a setup that did not finish.
        await _close(transport)
        raise
    serials = {inverter.serial for inverter in coordinator.data.inverters}
    async_migrate_devices(hass, entry.entry_id, serials)
    async_migrate_entity_ids(
        hass,
        entry.entry_id,
        legacy_name_from_entry(entry.data),
        serials,
        {inverter.serial: inverter.station_id for inverter in coordinator.data.inverters},
    )
    _drop_local_plant(hass, entry.entry_id)
    entry.runtime_data = coordinator
    # Options use OptionsFlowWithReload, and reconfigure and reauth reload through
    # async_update_reload_and_abort, so there is no update listener: the poll's own
    # writes to entry.data (address, framing, serial) must not reload the entry.
    closer = getattr(transport, "close", None)
    if closer is not None:
        entry.async_on_unload(closer)

    async def _save_on_stop(_event: Event) -> None:
        await coordinator.async_save_now()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _save_on_stop))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _close(transport: object) -> None:
    """Close a transport that has a socket. Cloud-only transports have none."""
    closer = getattr(transport, "close", None)
    if closer is not None:
        await closer()


def _drop_local_plant(hass: HomeAssistant, entry_id: str) -> None:
    """Detach the shared ``station:local`` placeholder plant older releases registered."""
    registry = dr.async_get(hass)
    device = device_for_identifier(registry, (DOMAIN, f"station:{LOCAL_STATION}"), entry_id)
    if device is None:
        return
    # Other local entries may still share it, so unlink this entry's devices first.
    for child in dr.async_entries_for_config_entry(registry, entry_id):
        if child.via_device_id == device.id:
            registry.async_update_device(child.id, via_device_id=None)
    detach_device(registry, device.id, entry_id)


async def async_remove_entry(hass: HomeAssistant, entry: SolisConfigEntry) -> None:
    """Delete what the entry left behind: the stored snapshot and its repairs."""
    await snapshot_store(hass, entry.entry_id).async_remove()
    for key in (*POLL_REPAIRS, ISSUE_LEGACY_CONTROL):
        ir.async_delete_issue(hass, DOMAIN, f"{key}_{entry.entry_id}")


async def async_unload_entry(hass: HomeAssistant, entry: SolisConfigEntry) -> bool:
    """Unload a config entry. Open repairs stay until their condition clears."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


def _build_transport(
    hass: HomeAssistant, entry: SolisConfigEntry
) -> SolisCloudTransport | SolisPriorityTransport:
    """Cloud only, local only, or local with cloud totals as a fallback."""
    source = str(entry.data.get(CONF_SOURCE, SOURCE_CLOUD))
    cloud: SolisCloudTransport | None = None
    if source in {SOURCE_CLOUD, SOURCE_BOTH} and entry.data.get(CONF_KEY_ID):
        client = SolisCloudClient(
            async_get_clientsession(hass),
            base_url=entry.data[CONF_API_URL],
            key_id=entry.data[CONF_KEY_ID],
            secret=entry.data[CONF_KEY_SECRET],
            timeout=float(entry.options.get(CONF_REQUEST_TIMEOUT, DEFAULT_REQUEST_TIMEOUT)),
            endpoint_interval=float(
                entry.options.get(CONF_ENDPOINT_INTERVAL, DEFAULT_ENDPOINT_INTERVAL)
            ),
        )
        cloud = SolisCloudTransport(
            client,
            set(entry.data.get(CONF_STATION_IDS, [])),
            time_zone=str(entry.options.get(CONF_TIME_ZONE, "")),
            hass_time_zone=hass.config.time_zone,
        )
    if source == SOURCE_CLOUD or not entry.data.get(CONF_LOGGER_HOST):
        if cloud is None:
            raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key="no_source")
        return cloud
    kind = str(entry.data.get(CONF_LOGGER_KIND) or "")
    serial_text = str(entry.data.get(CONF_LOGGER_SERIAL) or "0")
    logger_serial = int(serial_text) if serial_text.isdigit() else 0
    port_text = str(entry.data.get(CONF_LOGGER_PORT) or "")
    port = int(port_text) if port_text.isdigit() and int(port_text) > 0 else None
    function_text = str(entry.data.get(CONF_LOGGER_FUNCTION, 4))
    function = int(function_text) if function_text.isdigit() else 4
    timeout = min(
        LOCAL_TIMEOUT_CAP,
        float(entry.options.get(CONF_REQUEST_TIMEOUT, DEFAULT_REQUEST_TIMEOUT)),
    )
    local: SolisLocalTransport | SolisWebTransport
    if kind == LOGGER_WEB:
        local = SolisWebTransport(
            str(entry.data[CONF_LOGGER_HOST]),
            str(entry.data.get(CONF_LOGGER_PASSWORD) or ""),
            inverter_serial=str(entry.data.get(CONF_INVERTER_SERIAL) or ""),
            stick_serial=serial_text if serial_text != "0" else "",
            port=port,
            timeout=timeout,
            on_serial=lambda serial: _store_inverter_serial(hass, entry, serial),
        )
        return SolisPriorityTransport(source, local, cloud)
    local = SolisLocalTransport(
        str(entry.data[CONF_LOGGER_HOST]),
        logger_serial,
        slave=int(entry.data.get(CONF_SLAVE_ID, 1)),
        register_map=str(entry.data.get(CONF_REGISTER_MAP, REGISTER_STRING)),
        inverter_serial=str(entry.data.get(CONF_INVERTER_SERIAL) or ""),
        mac=str(entry.data.get(CONF_LOGGER_MAC) or ""),
        protocol=str(entry.data.get(CONF_LOGGER_PROTOCOL) or ""),
        serial_unsupported=bool(entry.data.get(CONF_SERIAL_UNSUPPORTED)),
        timeout=timeout,
        gap=LOCAL_REQUEST_GAP,
        port=port,
        kind=kind,
        stick_serial="" if kind in {"", LOGGER_SOLARMAN} else serial_text,
        function=function,
        on_host=lambda host, mac: _store_logger_host(hass, entry, host, mac),
        on_protocol=lambda protocol: _store_text(hass, entry, CONF_LOGGER_PROTOCOL, protocol),
        on_serial=lambda serial: _store_inverter_serial(hass, entry, serial),
    )
    return SolisPriorityTransport(source, local, cloud)


def _store_text(hass: HomeAssistant, entry: SolisConfigEntry, key: str, value: str) -> None:
    """Persist one string field when it changes. The transport already uses it."""
    if entry.data.get(key) == value:
        return
    hass.config_entries.async_update_entry(entry, data={**entry.data, key: value})


def _store_inverter_serial(hass: HomeAssistant, entry: SolisConfigEntry, serial: str) -> None:
    """Point existing entities at the inverter serial shared with SolisCloud.

    The registry rows move to ``{serial}_{key}`` here. Entities already running
    still carry the placeholder id, so a loaded entry is reloaded once to build
    them again under the new serial. During setup nothing is running yet.
    """
    old = str(entry.data.get(CONF_INVERTER_SERIAL) or "")
    if not serial or old == serial:
        return
    hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_INVERTER_SERIAL: serial})
    if not old:
        return
    async_adopt_inverter_serial(hass, entry.entry_id, old, serial)
    if entry.state is ConfigEntryState.LOADED:
        hass.config_entries.async_schedule_reload(entry.entry_id)


def _store_logger_host(hass: HomeAssistant, entry: SolisConfigEntry, host: str, mac: str) -> None:
    """Persist a DHCP or discovery address change. Logged once per new address."""
    if entry.data.get(CONF_LOGGER_HOST) == host and (
        not mac or entry.data.get(CONF_LOGGER_MAC) == mac
    ):
        return
    label = kind_label(str(entry.data.get(CONF_LOGGER_KIND) or ""))
    _LOGGER.info("%s logger %s is now at %s", label, entry.data.get(CONF_LOGGER_SERIAL), host)
    data = {**entry.data, CONF_LOGGER_HOST: host}
    if mac:
        data[CONF_LOGGER_MAC] = mac
    hass.config_entries.async_update_entry(entry, data=data)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Upgrade a ha_solis config entry to version 3. Does not import old domains."""
    if entry.version > 3:
        _LOGGER.error("This Solis config entry was written by a newer release; not loading it")
        return False
    _LOGGER.info("Migrating Solis config entry from version %s", entry.version)
    if entry.version < 2:
        had_control = bool(entry.data.get("portal_control_api"))
        data, options = migrate_entry_data(entry.data, entry.options)
        hass.config_entries.async_update_entry(
            entry, data=data, options=options, version=2, minor_version=1
        )
    else:
        had_control = False
    if entry.version < 3:
        data = {**entry.data, CONF_SOURCE: entry.data.get(CONF_SOURCE, SOURCE_CLOUD)}
        hass.config_entries.async_update_entry(entry, data=data, version=3, minor_version=1)
    if had_control:
        ir.async_create_issue(
            hass,
            DOMAIN,
            f"{ISSUE_LEGACY_CONTROL}_{entry.entry_id}",
            is_fixable=False,
            # Created once, during migration, so it must survive a restart.
            is_persistent=True,
            learn_more_url=LEARN_MORE[ISSUE_LEGACY_CONTROL],
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_LEGACY_CONTROL,
        )
    return True


def _known_device_keys(entry: SolisConfigEntry) -> set[str]:
    """Return the device identifiers present in the latest snapshot."""
    data = entry.runtime_data.data
    if data is None:
        return set()
    present = {f"inverter:{inverter.serial}" for inverter in data.inverters}
    present.update(f"station:{station.station_id}" for station in data.stations)
    present.update(f"collector:{collector.serial}" for collector in data.collectors)
    present.update(f"epm:{epm.serial}" for epm in data.epms)
    return present


async def async_remove_config_entry_device(
    hass: HomeAssistant,
    entry: SolisConfigEntry,
    device_entry: dr.DeviceEntry,
) -> bool:
    """Let the user delete a device the latest poll no longer contains."""
    del hass
    keys = {item[1] for item in device_entry.identifiers if item[0] == DOMAIN}
    if not keys:
        return False
    if getattr(entry, "runtime_data", None) is None:
        return True  # not loaded, so there is no live snapshot to protect
    return keys.isdisjoint(_known_device_keys(entry))
