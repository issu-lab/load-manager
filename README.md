# ⚡ Load Manager — Gestione Intelligente dei Carichi Elettrici

![Home Assistant](https://img.shields.io/badge/Home%20Assistant-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white)
![AppDaemon](https://img.shields.io/badge/AppDaemon-4.0+-00B4D8?style=for-the-badge&logo=python&logoColor=white)
![MQTT](https://img.shields.io/badge/MQTT-3.1.1-660099?style=for-the-badge&logo=eclipsemosquitto&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.9+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)
![Version](https://img.shields.io/badge/Version-2.1-orange?style=for-the-badge)

> Sistema automatico di protezione dal superamento della potenza contrattuale, con supporto fotovoltaico, notifiche e dashboard MQTT integrata.

---

## 🎯 Cosa fa

Hai mai avuto il contatore che salta perché hai acceso troppe cose insieme? **Load Manager** risolve questo problema in modo intelligente: monitora la potenza consumata in tempo reale e, quando si avvicina al limite contrattuale, spegne automaticamente i dispositivi meno prioritari — per poi riaccenderli non appena la situazione si normalizza.

Tutto questo senza che tu debba fare nulla. E se hai un impianto **fotovoltaico**, il sistema lo gestisce correttamente: quando stai producendo più di quanto consumi, non interviene mai.

---

## ✨ Funzionalità

- 🔴🟡🟢 **Tre zone energetiche** con soglie calcolate automaticamente
- ⚡ **Intervento immediato** sui picchi critici, con timer breve anti-spunti
- 📊 **Media mobile** per evitare falsi allarmi su variazioni transitorie
- ☀️ **Supporto fotovoltaico** — i valori negativi vengono gestiti correttamente
- 🔁 **Ripristino intelligente** in ordine LIFO con pausa esponenziale
- 🌡️ **Supporto climate** con salvataggio e ripristino della modalità (heat/cool/dry)
- 📱 **Notifiche push** configurabili tramite qualsiasi servizio di HA
- 📡 **Dashboard MQTT** con entità auto-discoverate in Home Assistant
- 🛡️ **Isteresi** sui confini di zona per evitare oscillazioni
- ⚙️ **100% configurabile** da file YAML, senza toccare il codice

---

## 🏗️ Architettura

Il sistema è composto da un orchestratore principale e sette moduli specializzati, ciascuno con una responsabilità precisa:

```
⚡ LoadManager (orchestratore)
│
├── 📡 PowerMonitor       → legge il sensore, gestisce reale/normalizzato/media
├── 🚦 StateManager       → determina la zona energetica con isteresi e timer
├── 🔌 DeviceManager      → interagisce con le entità di Home Assistant
├── ⬇️  SwitchOffLogic    → seleziona il dispositivo da spegnere per priorità
├── ⬆️  RestoreLogic      → gestisce il ripristino con pausa esponenziale
├── 🔔 NotificationManager → invia notifiche push
└── 📋 EventLogger        → registro eventi su MQTT
```

---

## 🚦 Le Zone Energetiche

Il sistema divide il consumo in tre zone, calcolate automaticamente dalla potenza contrattuale:

| Zona | Soglia | Comportamento |
|------|--------|---------------|
| 🟢 **Verde** | < 110% | Tutto ok. Tenta il ripristino dei dispositivi spenti. |
| 🟡 **Gialla** | 110% – 133% | Pre-allarme. Avvia un timer: se persiste, esegue un distacco. |
| 🔴 **Rossa** | > 133% | Sovraccarico. Interviene rapidamente dopo un breve timer anti-spunti. |

> **Esempio** con contratto da 3kW: Verde < 3300W · Gialla 3300–3990W · Rossa > 3990W

---

## 📡 Entità MQTT

Le entità vengono create **automaticamente** in Home Assistant al primo avvio tramite MQTT Discovery:

| Entità | Tipo | Descrizione |
|--------|------|-------------|
| `switch.gestione_energia_automazione_carichi` | 🔘 Switch | Abilita/disabilita il sistema |
| `sensor.gestione_energia_stato_carico` | 💬 Sensor | Stato testuale con zona e potenza |
| `sensor.gestione_energia_potenza_media_mobile` | ⚡ Sensor (W) | Media mobile normalizzata |
| `sensor.gestione_energia_potenza_reale` | ☀️ Sensor (W) | Potenza reale (negativa = produzione FV) |
| `sensor.gestione_energia_registro_eventi` | 📋 Sensor | Ultimi 5 eventi distacco/ripristino |

---

## 🗂️ Struttura File

```
/config/apps/
└── gestione_carichi/
    ├── __init__.py                  ← file vuoto (obbligatorio per Python)
    ├── load_manager.py              ← orchestratore principale
    ├── power_monitor.py             ← lettura e normalizzazione potenza
    ├── state_manager.py             ← gestione zone energetiche
    ├── switch_off_logic.py          ← selezione dispositivo da spegnere
    ├── restore_logic.py             ← logica di ripristino
    ├── device_manager.py            ← interazione con Home Assistant
    ├── notification_manager.py      ← notifiche push
    ├── event_logger.py              ← registro eventi
    └── load_manager_config.yaml     ← tutta la configurazione
```

---

## ⚙️ Installazione

### 1. Prerequisiti

- [Home Assistant](https://www.home-assistant.io/) con add-on **AppDaemon** installato
- Broker **MQTT** attivo e raggiungibile (es. [Mosquitto](https://mosquitto.org/))
- Integrazione **MQTT** attiva in Home Assistant

### 2. Copia i file

Copia l'intera cartella `gestione_carichi` in `/config/apps/` e crea il file `__init__.py` vuoto:

```bash
touch /config/apps/gestione_carichi/__init__.py
```

### 3. Configura `appdaemon.yaml`

```yaml
appdaemon:
  latitude: XX.XXXXXX
  longitude: X.XXXXXX
  elevation: X
  time_zone: Europe/Rome
  plugins:
    HASS:
      type: hass
      token: !env_var SUPERVISOR_TOKEN
    MQTT:
      type: mqtt
      namespace: appdaemon
      client_host: XXX.XXX.XXX.XXX    # IP del tuo broker MQTT
      client_port: 1883
      client_user: "utente_mqtt"
      client_password: "password_mqtt"
      client_id: "ad_gestione_carichi"
      subscribe_topics:
        - "appdaemon/gestione_energia/#"
http:
  url: http://0.0.0.0:5050
admin:
api:
```

### 4. Configura `apps.yaml`

```yaml
load_manager:
  module: gestione_carichi.load_manager
  class: LoadManager
```

### 5. Configura i tuoi dispositivi

Edita `load_manager_config.yaml` con i tuoi valori:

```yaml
power_sensor: "sensor.nome_sensore_potenza"
contracted_power: 3000        # la tua potenza contrattuale in Watt
notification_service: "notify.nome_servizio"

devices:
  - name: "Scaldabagno"
    entity_type: "switch"
    switch: "switch.entity_id_scaldabagno"
    power_sensor: "sensor.potenza_scaldabagno"
    estimated_power: 1300
    priority: 1               # 1 = ultimo a spegnersi

  - name: "Termostato"
    entity_type: "climate"
    climate: "climate.entity_id_termostato"
    power_sensor: null
    estimated_power:
      heat: 950
      cool: 1200
    priority: 2
```

### 6. Riavvia AppDaemon

Dopo il riavvio, verifica nei log la presenza dei messaggi di inizializzazione. Le entità MQTT appariranno automaticamente in Home Assistant entro pochi secondi.

---

## 🔧 Parametri di Configurazione

| Parametro | Default | Descrizione |
|-----------|---------|-------------|
| `power_sensor` | — | Entity ID del sensore di potenza (**obbligatorio**) |
| `contracted_power` | — | Potenza contrattuale in Watt (**obbligatorio**) |
| `timer_red_seconds` | `10` | Timer zona rossa (anti-spunti di avviamento) |
| `timer_yellow_seconds` | `100` | Timer zona gialla prima del distacco |
| `delay_between_switchoff` | `5` | Secondi tra un distacco e il successivo |
| `delay_restore_minutes` | `1` | Minuti di attesa prima del ripristino |
| `exponential_pause_base` | `5` | Base per pause esponenziali in secondi |
| `loop_interval_seconds` | `5` | Intervallo del ciclo principale |
| `notification_service` | `notify.notify` | Servizio notifiche di Home Assistant |

---

## 🛠️ Tecnologie Utilizzate

| Tecnologia | Ruolo |
|------------|-------|
| [AppDaemon](https://appdaemon.readthedocs.io/) | Runtime Python per automazioni HA |
| [MQTT](https://mqtt.org/) | Comunicazione stato e comandi |
| [MQTT Discovery](https://www.home-assistant.io/integrations/mqtt/#mqtt-discovery) | Creazione automatica entità in HA |
| [PyYAML](https://pyyaml.org/) | Parsing configurazione |
| [Python 3.9+](https://www.python.org/) | Linguaggio di implementazione |

---

## 📄 Licenza

Distribuito sotto licenza MIT. Libero per uso personale e commerciale.
