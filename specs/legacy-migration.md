---
id: legacy-migration
type: module-design
status: active
title: Import leftover solis entries and rewrite legacy ids
parent: solis-architecture
references: [solis-api-research]
---

## Responsibility

Carry a leftover `solis` installation (this project through v0.7.1, or
hultenvp/solis-sensor 4.x) onto `ha_solis` without losing configuration or
recorder history. The user starts and confirms the import in the config
flow. `import_legacy.py` classifies the old entry, copies data and options,
re-keys entity and device registry rows, and removes the old entry only
after the new one owns those rows. Unique-id rewrites after the first poll
live in `migration.py`. `async_migrate_entry` only upgrades a `ha_solis`
entry's version. Startup does not import leftover `solis` entries.

## Behaviour

- **Config entries.** A leftover entry is classified from its data shape:
  solis-sensor keys (`portal_*`) or version 1 without ha-solis keys, versus
  ha-solis keys (`key_id`, `logger_host`, `source`, `station_ids`) or
  version 2+. Version 1 solis-sensor data is converted (`portal_*` dropped,
  password dropped on purpose) and stored as version 3 with `source` cloud.
  A previous ha-solis entry keeps its data and options. An entry that had
  the control API enabled gets the non-fixable `legacy_control` repair
  (with a learn-more link) explaining that control is not carried over;
  schedules already on the inverter are left alone. The import is
  idempotent: a second run finds nothing left, cancel leaves the old entry,
  and a confirmed import that was interrupted finishes on the next setup of
  the new entry.
- **Entity ids.** Unique ids `{serial}{config name} {sensor label}` (spaces
  as underscores, English labels from upstream's `SENSOR_TYPES`) become
  `{serial}_{key}`, including phase (voltage, current and `Grid Phase{n}
  Power`) and PV-string sensors, `Timestamp Measurements Received`
  (`data_timestamp`), and the lifetime counters `Total Energy Purchased`
  (`grid_import_total`), `Total On-grid Energy` (`grid_export_total`) and
  `Total Energy Used` / Ginlong `Total Consumption Energy` (`load_total`).
  Plant daily import, export and load move onto the plant device and keep
  their entity id. If a fresh new entity already exists beside the legacy
  one, the legacy entity id is kept and the duplicate removed. A row that
  already holds the stable id because it was itself migrated
  (`previous_unique_id` set) is never removed: on a multi-inverter plant each
  inverter had its own copy of a plant counter, the first keeps the stable id
  and the others stay on their legacy ids with their history.
- **Device ids.** `{serial}_SolisCloud`-style devices are retargeted to
  `inverter:{serial}`; if the new device already exists, the legacy one is
  detached from the entry so a partial migration leaves one device.
- **Placeholder serials.** A local entry that only knew `L` + logger serial
  is moved onto the real inverter serial once SolisCloud or the serial
  registers supply it (`async_adopt_inverter_serial`).
- **Late inverters.** Migration runs again when an inverter missing at
  startup appears later.
- **Moving to a stick.** A migrated entry is a cloud entry, so Reconfigure →
  Logger makes it `both` and Connection can then make it `local`. Entity ids
  are `{serial}_{key}` for either source, so the stick drives the same rows
  when it reports the inverter serial SolisCloud uses. A local poll does not
  prune plant, EPM or other inverter devices (see `entities`), so the plant
  counters that migration moved onto the plant device keep their rows.

## Boundary

- Touches only the entity and device registries and entry data; never the
  recorder.
- Called from `integration-setup` (entry setup and migration) and from the
  entity platforms in `entities` before entities are added.
