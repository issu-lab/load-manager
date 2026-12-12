> [!IMPORTANT]
> **Superseded by [loadManager — native Home Assistant integration](https://github.com/issu-lab/loadmanager).**
> New installations should use the native integration, available as stable
> [v0.1.0](https://github.com/issu-lab/loadmanager/releases/tag/v0.1.0), without
> AppDaemon or MQTT. This repository is retained as historical reference.
> The legacy deployment at Lodi has been removed after supervised native trials.
> Migration requires manual configuration; never run both managers on the same loads.

![Load Manager](assets/load-manager-banner.png)

<div align="center">

[![Status](https://img.shields.io/badge/status-superseded-808080?style=flat-square)](#project-status)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-41BDF5?style=flat-square&logo=homeassistant&logoColor=white)](https://www.home-assistant.io/)
[![AppDaemon](https://img.shields.io/badge/AppDaemon-4.x-C346F4?style=flat-square)](https://appdaemon.readthedocs.io/)
[![MQTT](https://img.shields.io/badge/MQTT-required-660066?style=flat-square&logo=eclipsemosquitto&logoColor=white)](https://mqtt.org/)
[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-C346F4?style=flat-square)](LICENSE)

**Intelligent electrical load management for Home Assistant.**

Load Manager is an AppDaemon application built to monitor household power demand, disconnect configured loads when consumption remains above safe thresholds, and restore them when sufficient power becomes available again.

</div>

---

## Project Status

| Field | Current state |
|---|---|
| **Maturity** | Superseded by native loadManager |
| **Used in my homelab** | Legacy deployment retired at Lodi |
| **Recommended for production** | ❌ No |
| **Setup difficulty** | 🔴 Advanced |
| **Documentation** | 🟡 In progress |
| **Current code version** | `2.2` |

> [!NOTE]
> **Advanced setup:** Load Manager requires a working AppDaemon and MQTT environment, manual YAML configuration, and careful testing of device priorities and power thresholds.

> [!WARNING]
> Load Manager can automatically turn configured devices off and on. It is not a replacement for certified electrical protections, circuit breakers or load-control hardware. Test every device carefully and never use it to control safety-critical equipment.

---

## Why It Exists

Load Manager was created for a real homelab requirement: preventing avoidable power-limit trips while keeping useful loads available whenever possible.

Instead of reacting to every short spike, it combines instantaneous power, a moving average, configurable timers and device priorities. Photovoltaic export is also handled correctly: negative readings remain visible for monitoring but are normalized to zero for load-control decisions.

---

## How It Works

The configured power sensor is evaluated every few seconds. Load Manager assigns the current demand to one of three energy zones:

| Zone | Default threshold | Signal used | Behaviour |
|---|---:|---|---|
| 🟢 **Green** | Below 110% | Moving average | Keeps loads active and attempts safe restoration. |
| 🟡 **Yellow** | 110%–133% | Moving average | Starts a persistence timer before disconnecting a load. |
| 🔴 **Red** | Above 133% | Instant normalized power | Uses a short anti-spike timer, then disconnects a load quickly. |

With a `3000 W` contract, the default thresholds are:

```text
Green   < 3300 W
Yellow  3300–3990 W
Red     > 3990 W
```

A fixed `50 W` hysteresis prevents rapid switching around zone boundaries.

---

## Features

- ⚡ Three-zone load-control logic.
- 📊 Moving-average filtering for transient changes.
- 🔴 Faster response to critical instantaneous peaks.
- ☀️ Correct handling of negative photovoltaic readings.
- 🔌 Priority-based load disconnection.
- 🔁 LIFO restoration with exponential pause and final delay.
- 🌡️ Support for `switch`, `climate` and `input_boolean` entities.
- 💾 Persistent climate-mode restoration through `climate_states.json`.
- 📱 Configurable Home Assistant notifications.
- 📡 MQTT Discovery entities for monitoring and control.
- 🧾 An MQTT event history containing the latest five actions.
- ⚙️ YAML configuration without editing the Python modules.

---

## Architecture

```text
LoadManager
├── PowerMonitor          Reads real, normalized and average power
├── StateManager          Selects the energy zone and manages timers
├── DeviceManager         Controls Home Assistant entities
├── SwitchOffLogic        Selects the next load by priority
├── RestoreLogic          Validates and schedules safe restoration
├── NotificationManager   Sends Home Assistant notifications
└── EventLogger           Publishes recent events through MQTT
```

The modules use relative Python imports and must be installed together inside one AppDaemon application directory.

---

## Requirements

- Home Assistant.
- AppDaemon 4.x, installed as an add-on or standalone.
- An MQTT broker reachable from AppDaemon.
- The MQTT integration enabled in Home Assistant.
- A Home Assistant sensor reporting current household power in watts.

---

## Installation

### 1. Create the application directory

Create the following structure inside the AppDaemon `apps` directory:

```text
/config/apps/
└── load_manager/
    ├── __init__.py
    ├── load_manager.py
    ├── power_monitor.py
    ├── state_manager.py
    ├── switch_off_logic.py
    ├── restore_logic.py
    ├── device_manager.py
    ├── notification_manager.py
    ├── event_logger.py
    └── load_manager_config.yaml
```

Copy all Python modules from this repository into that directory. The `__init__.py` file is required because the application uses relative imports.

### 2. Configure the AppDaemon application

Add the application to `apps.yaml`:

```yaml
load_manager:
  module: load_manager.load_manager
  class: LoadManager
```

### 3. Configure MQTT in AppDaemon

Load Manager expects an MQTT plugin using the `appdaemon` namespace. Adapt this example to your environment:

```yaml
appdaemon:
  plugins:
    HASS:
      type: hass
      token: !env_var SUPERVISOR_TOKEN
    MQTT:
      type: mqtt
      namespace: appdaemon
      client_host: 192.0.2.10
      client_port: 1883
      client_user: "mqtt-user"
      client_password: "change-me"
      client_id: "appdaemon-load-manager"
      subscribe_topics:
        - "appdaemon/gestione_energia/#"
```

> [!IMPORTANT]
> Never commit real MQTT credentials, Home Assistant tokens or private entity details to a public repository.

### 4. Create `load_manager_config.yaml`

This file is intentionally excluded by `.gitignore` because every installation has different entities and may contain private infrastructure details.

```yaml
power_sensor: "sensor.house_power"
contracted_power: 3000

timer_red_seconds: 10
timer_yellow_seconds: 100
delay_between_switchoff: 5
delay_restore_minutes: 1
exponential_pause_base: 5
loop_interval_seconds: 5

notification_service: "notify.notify"

devices:
  - name: "Water heater"
    entity_type: "switch"
    switch: "switch.water_heater"
    power_sensor: "sensor.water_heater_power"
    estimated_power: 1300
    priority: 10

  - name: "Heat pump"
    entity_type: "climate"
    climate: "climate.heat_pump"
    power_sensor: null
    estimated_power:
      heat: 950
      cool: 1200
      dry: 400
    priority: 5
```

Higher priority values are disconnected first: priority `10` is shed before priority `1`.

### 5. Restart and verify

Restart AppDaemon and inspect its logs. After approximately five seconds, MQTT Discovery should create the Load Manager entities in Home Assistant.

Start with non-critical test devices and conservative thresholds. Confirm both disconnection and restoration behaviour before adding more loads.

---

## Configuration Reference

| Parameter | Default | Purpose |
|---|---:|---|
| `power_sensor` | Required | Home Assistant power sensor entity ID. |
| `contracted_power` | Required | Contracted power in watts. |
| `timer_red_seconds` | `10` | Persistence time for the red zone. |
| `timer_yellow_seconds` | Required | Persistence time for the yellow zone. |
| `delay_between_switchoff` | `5` | Minimum seconds between two disconnections. |
| `delay_restore_minutes` | `1` | Final delay after restoration conditions become valid. |
| `exponential_pause_base` | `5` | Base seconds for repeated-disconnection backoff. |
| `loop_interval_seconds` | `5` | Main evaluation interval. |
| `notification_service` | `notify.notify` | Home Assistant notification service. |
| `devices` | `[]` | Devices managed by the application. |

Supported `entity_type` values are `switch`, `climate` and `input_boolean`.

---

## MQTT Entities

MQTT Discovery groups the following entities under the **Gestione Energia** device:

| Entity | Purpose |
|---|---|
| `switch.gestione_energia_automazione_carichi` | Enables or disables automatic load management. |
| `sensor.gestione_energia_stato_carico` | Reports the current zone and power state. |
| `sensor.gestione_energia_potenza_media_mobile` | Reports normalized moving-average power. |
| `sensor.gestione_energia_potenza_reale` | Reports the original reading, including photovoltaic export. |
| `sensor.gestione_energia_registro_eventi` | Shows the latest five disconnection and restoration events. |

```text
State topic:   appdaemon/gestione_energia/state
Command topic: appdaemon/gestione_energia/cmd/switch
```

The internal MQTT identifiers remain in Italian for compatibility with existing installations.

---

## Known Limitations

- There is currently no automated test suite or published compatibility matrix.
- The 110% and 133% thresholds and the `50 W` hysteresis are defined in code rather than YAML.
- If the main power sensor becomes unavailable, the monitor keeps using its last valid reading instead of entering a dedicated fail-safe state.
- The list of loads disconnected by the application is stored in memory and is lost when AppDaemon restarts.
- Climate modes are persisted, but event history and restoration tracking reset on restart.
- MQTT device names, entity identifiers and topics currently use the original Italian naming.

These limitations are the main reason the project is not currently recommended for production use.

---

## Troubleshooting

<details>
<summary><strong>MQTT entities do not appear in Home Assistant</strong></summary>

Confirm that the MQTT integration is active, the broker is reachable from AppDaemon and the `appdaemon` namespace is configured. Discovery messages are published approximately five seconds after initialization.

</details>

<details>
<summary><strong>AppDaemon cannot import <code>load_manager.load_manager</code></strong></summary>

Verify the directory name, the `apps.yaml` module path and the presence of `__init__.py`.

</details>

<details>
<summary><strong>Power remains at zero or does not update</strong></summary>

Verify `power_sensor` and confirm that the Home Assistant entity returns a numeric value instead of `unknown` or `unavailable`.

</details>

<details>
<summary><strong>A climate entity restores the wrong mode</strong></summary>

Confirm that AppDaemon can write `climate_states.json` inside the application directory.

</details>

---

## License

Released under the [MIT License](LICENSE).

---

<div align="center">

This project is part of the **iSSU Open Homelab ecosystem**.

<a href="https://github.com/issu-lab/Open-Homelab">
  <img src="assets/issu-open-homelab-badge.png"
       alt="Explore iSSU Open Homelab"
       width="480">
</a>

</div>
