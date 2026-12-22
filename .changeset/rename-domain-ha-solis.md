---
"ha-solis-release-tools": minor
---

Rename the integration domain from `solis` to `ha_solis` so it no longer shares a HACS folder with hultenvp/solis-sensor. This is a minor bump: the project is still on 0.x, and a domain rename is breaking for the install folder, but existing setups move through an explicit import that keeps entity IDs and history. Users of Solis through v0.7.1 and of solis-sensor start that import from the config flow and confirm it; nothing migrates at startup.
