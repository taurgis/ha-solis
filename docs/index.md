---
layout: home
title: Solis for Home Assistant
titleTemplate: false
description: Read Solis inverters, batteries and plants in Home Assistant from SolisCloud or a data logger on your network. Read-only, with no inverter control.

hero:
  name: Solis for Home Assistant
  text: Your inverter, on your own terms
  tagline: Live power, energy and battery charge in Home Assistant. Read SolisCloud, the data logger on your network, or the stick with SolisCloud as a backup. Grid and hybrid, single phase and three phase. It never changes inverter settings.
  actions:
    - theme: brand
      text: Get started
      link: /installation
    - theme: alt
      text: Which stick do I have?
      link: /#which-connection-should-i-pick
    - theme: alt
      text: See the sensors
      link: /entities

features:
  - icon: ☀️
    title: Inverter, battery and plant
    details: AC power, energy, temperature, frequency, phases and PV strings. Hybrids add battery charge, power and health. The plant, the data logger and an export power manager are devices when the account has them.
    link: /entities
    linkText: Every sensor
  - icon: 🔌
    title: Cloud, the stick, or both
    details: SolisCloud only, the stick on your network, or the stick first with SolisCloud when the stick is busy and for values the stick does not have.
    link: /configuration
    linkText: Choose a connection
  - icon: 📊
    title: Energy dashboard ready
    details: Lifetime production, battery charge and discharge, and, from SolisCloud, grid import, grid export and house load. They are total_increasing energy sensors.
    link: /examples#energy-dashboard
    linkText: Dashboard slots
  - icon: 🔍
    title: Solarman sticks show up on their own
    details: DLS-W, DLS-L, LSW-3 and LSE-3 answer a network search while the inverter is producing. Home Assistant follows one when the router gives it a new address. Other sticks need the address typed.
    link: /configuration#discovery
    linkText: How discovery works
  - icon: 🔔
    title: Alarms you can automate
    details: The alarm sensor carries the Solis code, message and advice. Warn when the battery runs low, or run a load while the plant is exporting. There is no control action to change the inverter.
    link: /use-cases
    linkText: Use cases
  - icon: 🛡️
    title: Read-only, and patient with the stick
    details: It never writes settings or battery schedules. Register reads go out one at a time on one connection, and a stick that resets is given a pause instead of another burst of requests.
    link: /limitations
    linkText: Known limitations
---

<div class="sol-proof">

- Free and Apache-2.0
- Read-only
- Home Assistant 2025.10 or newer
- Can import solis-sensor or an earlier Solis release and keep entity IDs
- [![Latest release](https://img.shields.io/github/v/release/taurgis/ha-solis?label=release&color=b06118)](https://github.com/taurgis/ha-solis/releases)

</div>

## See it in Home Assistant

Lab views against the mock SolisCloud API. The numbers are sample data.

<div class="sol-gallery">
<figure>
<a href="/screenshots.html"><img src="./screenshots/devices.png" alt="Home Assistant devices list with Solis plants, inverters, data loggers and an export power manager." loading="lazy" /></a>
<figcaption>Plants, inverters, loggers and an export power manager.</figcaption>
</figure>
<figure>
<a href="/screenshots.html"><img src="./screenshots/north-roof.png" alt="Home Assistant device page for a single-phase Solis inverter with AC power, energy, grid and PV string sensors." loading="lazy" /></a>
<figcaption>A single-phase inverter: power, energy, grid and strings.</figcaption>
</figure>
<figure>
<a href="/screenshots.html"><img src="./screenshots/barn-hybrid.png" alt="Home Assistant device page for a hybrid Solis inverter showing battery charge, battery power and an alarm." loading="lazy" /></a>
<figcaption>A hybrid: battery charge, power and an open alarm.</figcaption>
</figure>
</div>

[Open the lab screenshots →](/screenshots)

## Is this for me?

You're set if:

- You have a **Solis inverter** you can read through SolisCloud or a supported local stick: grid or hybrid, single phase or three phase, with or without a battery.
- You run **Home Assistant 2025.10.0 or newer**, with [HACS](https://hacs.xyz/) or by copying `custom_components/ha_solis` into your config directory.
- For SolisCloud, you can create an **API key** under Account → Basic settings → API management. The key ID and secret are enough. Your portal username and password are not used. Solis sometimes shows that page only after a support ticket.
- For a local stick, Home Assistant and the stick are on the **same network**, and you can set it up while the inverter is producing. The stick is powered by the inverter and is off at night.

This is not the integration to change inverter settings or battery schedules, and it does not speak the legacy Ginlong portal API. S4-WIFI-ST, S6 USB and 4G/GPRS sticks have no known local port, so they are read through SolisCloud.

## Three steps to live readings

1. **Install** from HACS as a custom repository (`https://github.com/taurgis/ha-solis`, category Integration), or copy `custom_components/ha_solis`, then restart Home Assistant.
2. **Add Solis** under Settings → Devices & services → Add integration, and pick **SolisCloud only**, **Local stick only**, **Local stick with SolisCloud backup**, or **Import an existing Solis setup**.
3. **Connect.** For SolisCloud, paste the key ID and secret and choose the plants. For a stick, Auto-detect works for most loggers. Reserve the stick's IP address in your router so it does not change.

Replacing [hultenvp/solis-sensor](https://github.com/hultenvp/solis-sensor), or upgrading from Solis v0.7.1 or earlier? Install this release, then import the existing setup from the config flow. Entity IDs and history are kept. [Installation](/installation#replacing-hultenvp-solis-sensor) has the steps.

<div class="sol-cta">

[Get started](/installation){.sol-button} [Check your stick](/#which-connection-should-i-pick){.sol-button .sol-button-alt}

</div>

## Which connection should I pick?

| Your stick | Pick | Notes |
| --- | --- | --- |
| Solarman / IGEN stick: DLS-W, DLS-L, LSW-3, LSE-3 | Local stick (or Local stick with SolisCloud backup) | Found automatically on your network while the inverter is producing. |
| Solis S2-WL-ST (Wi-Fi + LAN) | Local stick, after Modbus TCP is enabled on the stick firmware | Solis's own guide says enabling Modbus TCP disconnects the stick from SolisCloud. Some firmware builds are reported to allow both. See [S2-WL-ST local reads](/research/s2-wl-st). |
| Solis S3-class Wi-Fi stick whose only local service is a status web page | Local stick, logger type **Solis stick with only a status web page** | Only what the page shows, refreshed by the stick about every five minutes. |
| Solis S5-WiFi-ST | Local stick, logger type **Solis S5-WiFi-ST (experimental)**, or SolisCloud | Solis does not officially support local access, and newer firmware closes port 502. Add SolisCloud as backup. |
| RS485 gateway (Waveshare, Elfin EW11, USR) wired to the inverter | Local stick, logger type **RS485 gateway** | Modbus TCP mode or transparent mode, to match the gateway. |
| S4-WIFI-ST, S6 USB, 4G/GPRS sticks, or you are not sure | SolisCloud | No local port is known for these sticks. If you find one open, please [open an issue](https://github.com/taurgis/ha-solis/issues). |

To find your stick model, read the label on the stick, or open the plant's data logger in the SolisCloud app and check the logger details. Each model is written up in [Dongles and gateways](/research/dongles).

> [!NOTE] Independent project
> This is a free, Apache-2.0 community project. It is not made, endorsed, or supported by Ginlong (Ningbo) Technologies or Solis. It is read-only. Read the [limitations](/limitations) before you rely on it.
