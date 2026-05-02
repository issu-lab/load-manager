# Load Manager — Documentazione Tecnica

Sistema di gestione automatica dei carichi elettrici per Home Assistant, implementato come app AppDaemon. Monitora la potenza consumata e gestisce automaticamente lo spegnimento e il ripristino dei dispositivi per evitare il superamento della potenza contrattuale.

---

## Indice

1. [Architettura](#architettura)
2. [Logica di Funzionamento](#logica-di-funzionamento)
3. [Moduli](#moduli)
4. [Configurazione](#configurazione)
5. [Entità MQTT](#entità-mqtt)
6. [Procedura di Installazione](#procedura-di-installazione)
7. [Risoluzione Problemi](#risoluzione-problemi)

---

## Architettura

Il sistema è composto da un orchestratore principale (`LoadManager`) e sette moduli specializzati, ciascuno con una responsabilità precisa.

```
load_manager.py          ← Orchestratore principale
├── power_monitor.py     ← Lettura e normalizzazione potenza
├── state_manager.py     ← Gestione zone (Verde / Gialla / Rossa)
├── switch_off_logic.py  ← Selezione dispositivo da spegnere
├── restore_logic.py     ← Logica di ripristino con pause esponenziali
├── device_manager.py    ← Interazione con entità Home Assistant
├── notification_manager.py  ← Invio notifiche
└── event_logger.py      ← Registro eventi su MQTT
```

La configurazione è completamente esternalizzata nel file `load_manager_config.yaml`, rendendo il sistema portabile tra diverse installazioni senza modificare il codice.

---

## Logica di Funzionamento

### Ciclo Principale

Il sistema esegue un loop ogni `loop_interval_seconds` (default 5s). Ad ogni ciclo:

1. Legge la potenza dal sensore
2. Calcola la potenza normalizzata e la media mobile
3. Determina la zona energetica attuale
4. Esegue l'azione appropriata (distacco, attesa, o ripristino)
5. Pubblica lo stato su MQTT

### Gestione Valori Negativi (Fotovoltaico)

Il sensore può restituire valori negativi quando la produzione fotovoltaica supera il consumo. Il sistema gestisce questo caso su tre livelli:

| Valore | Utilizzo |
|--------|----------|
| **Potenza Reale** | Pubblicata su log e MQTT così com'è, anche negativa. Permette di verificare che il sistema stia funzionando e di monitorare la produzione FV. |
| **Potenza Normalizzata** | `max(0, reale)`. Usata per la zona rossa e per alimentare la media mobile. Mai negativa. |
| **Media Mobile** | Calcolata sui valori normalizzati. Usata per zona gialla e verde. |

### Zone Energetiche

Il sistema opera su tre zone, calcolate automaticamente dalla potenza contrattuale:

```
Zona Verde  →  potenza < contracted_power × 1.10
Zona Gialla →  contracted_power × 1.10  ≤  potenza < contracted_power × 1.33
Zona Rossa  →  potenza ≥ contracted_power × 1.33
```

**Esempio con contracted_power = 3000W:**
- Zona Verde: < 3300W
- Zona Gialla: 3300W – 3990W
- Zona Rossa: > 3990W

#### Zona Verde
Nessun intervento. Il sistema tenta il ripristino dei dispositivi precedentemente spenti, in ordine LIFO (ultimo spento = primo ripristinato).

#### Zona Gialla
Il sistema accumula tempo tramite un timer. Se la potenza rimane in zona gialla per più di `timer_yellow_seconds` secondi consecutivi, viene eseguito un distacco. Il timer si azzera dopo ogni distacco.

#### Zona Rossa
Usa la **potenza istantanea normalizzata** (non la media) per reagire più rapidamente ai sovraccarichi. Anche qui è presente un timer breve (`timer_red_seconds`, default 10s) per filtrare gli spunti di avviamento degli elettrodomestici ed evitare distacchi inutili.

#### Isteresi
Per evitare oscillazioni sui confini di zona, è applicata un'isteresi di 50W sia per il rientro rossa→gialla che per gialla→verde. Il sistema rimane nella zona superiore finché la potenza non scende di almeno 50W sotto la soglia.

### Priorità di Distacco

Ogni dispositivo ha una priorità da 1 a 10:
- **Priorità alta (10)** → primo ad essere spento
- **Priorità bassa (1)** → ultimo ad essere spento, primo ad essere ripristinato

Il ripristino segue l'ordine **LIFO**: l'ultimo dispositivo spento (quello a priorità più bassa) è il primo ad essere ripristinato.

### Logica di Ripristino

Prima di riaccendere un dispositivo, il sistema verifica tre condizioni in sequenza:

1. **Pausa esponenziale**: se il dispositivo è stato spento più volte, il tempo di attesa aumenta esponenzialmente (`exponential_pause_base × 2^(n-1)`), fino a un massimo di 900 secondi.
2. **Potenza disponibile**: la potenza disponibile deve essere sufficiente a coprire il consumo del dispositivo con un margine di sicurezza.
3. **Delay finale**: una volta soddisfatte le condizioni 1 e 2, il sistema attende comunque `delay_restore_minutes` minuti prima di procedere al ripristino.

Se il dispositivo risulta già fisicamente acceso (riacceso manualmente), viene rimosso dalla lista di gestione senza ulteriori interventi.

### Delay tra Distacchi

Per evitare di spegnere più dispositivi in rapida successione, tra un distacco e il successivo viene rispettato un delay minimo configurabile (`delay_between_switchoff`).

### Persistenza Modalità Clima

La modalità operativa dei dispositivi `climate` (heat/cool/dry) viene salvata su file JSON (`climate_states.json`) prima di ogni spegnimento. Questo garantisce il ripristino corretto della modalità anche dopo un riavvio di AppDaemon.

### Fase di Avvio

Al primo avvio il sistema attende `startup_limit` cicli (default 4 × 5s = 20s) prima di iniziare a operare, per permettere alla media mobile di stabilizzarsi.

---

## Moduli

### `power_monitor.py`
Gestisce la lettura del sensore e fornisce tre valori distinti:
- `get_current_power()` — valore reale grezzo, anche negativo
- `get_normalized_power()` — `max(0, reale)`, mai negativo
- `get_average_power()` — media mobile degli ultimi 4 valori normalizzati (~20s)

### `state_manager.py`
Determina la zona energetica applicando isteresi. Gestisce due timer separati:
- `red_timer` — per la zona rossa (su istantaneo normalizzato)
- `yellow_timer` — per la zona gialla (su media mobile)

### `switch_off_logic.py`
Seleziona il dispositivo da spegnere ordinando per priorità decrescente. Usa l'`entity_id` come chiave univoca per evitare doppi interventi.

### `restore_logic.py`
Gestisce la logica di ripristino con pausa esponenziale e delay finale. Traccia la cronologia dei distacchi per dispositivo tramite `entity_id`.

### `device_manager.py`
Unico punto di interazione con Home Assistant. Gestisce switch, climate e input_boolean con metodi specifici per ciascun tipo. Salva e ripristina la modalità dei dispositivi climate su file JSON persistente.

### `notification_manager.py`
Invia notifiche tramite il servizio configurato nello YAML. Il fallback è `notify.notify` (servizio generico di HA).

### `event_logger.py`
Mantiene uno storico degli ultimi 5 eventi (distacchi e ripristini) e lo pubblica su MQTT ad ogni aggiornamento.

---

## Configurazione

### `load_manager_config.yaml`

```yaml
# Sensore di potenza principale (può restituire valori negativi con FV)
power_sensor: "sensor.nome_sensore_potenza"

# Potenza contrattuale in Watt
contracted_power: 3000

# Timer zona rossa in secondi (su potenza istantanea, filtra spunti)
timer_red_seconds: 10

# Timer zona gialla in secondi (su media mobile)
timer_yellow_seconds: 100

# Delay minimo tra un distacco e il successivo (secondi)
delay_between_switchoff: 5

# Attesa minima prima del ripristino (minuti)
delay_restore_minutes: 1

# Base per le pause esponenziali (secondi)
# 1° distacco: 5s, 2°: 10s, 3°: 20s, 4°: 40s ...
exponential_pause_base: 5

# Intervallo loop principale (secondi)
loop_interval_seconds: 5

# Servizio di notifica HA
notification_service: "notify.nome_servizio"

devices:
  - name: "Nome Dispositivo"
    entity_type: "switch"           # switch | climate | input_boolean
    switch: "switch.entity_id"      # entity_id corrispondente al tipo
    power_sensor: "sensor.potenza"  # opzionale, se assente usa estimated_power
    estimated_power: 1300           # consumo stimato in W
    priority: 1                     # 1 (ultimo a spegnersi) → 10 (primo)
    description: "Descrizione"

  # Esempio climate con consumi differenziati per modalità
  - name: "Termostato"
    entity_type: "climate"
    climate: "climate.entity_id"
    power_sensor: null
    estimated_power:
      heat: 950
      cool: 1200
      dry: 400
    priority: 2
    description: "Termostato"
```

---

## Entità MQTT

Il sistema crea automaticamente le seguenti entità in Home Assistant tramite MQTT Discovery:

| Entità | Tipo | Descrizione |
|--------|------|-------------|
| `switch.gestione_energia_automazione_carichi` | Switch | Abilita/disabilita il sistema da HA |
| `sensor.gestione_energia_stato_carico` | Sensor | Stato testuale con zona e potenza |
| `sensor.gestione_energia_potenza_media_mobile` | Sensor (W) | Media mobile potenza normalizzata |
| `sensor.gestione_energia_potenza_reale` | Sensor (W) | Potenza reale dal sensore (anche negativa) |
| `sensor.gestione_energia_registro_eventi` | Sensor | Ultimi 5 eventi di distacco/ripristino |

Tutte le entità sono raggruppate sotto il device **"Gestione Energia"** in HA.

Il topic di stato è: `appdaemon/gestione_energia/state`
Il topic di comando è: `appdaemon/gestione_energia/cmd/switch`

---

## Procedura di Installazione

### Prerequisiti

- Home Assistant con AppDaemon installato (come add-on o standalone)
- Broker MQTT configurato e raggiungibile
- Integrazione MQTT attiva in Home Assistant

### 1. Struttura Cartelle

Creare la seguente struttura nella cartella `apps` di AppDaemon:

```
/config/apps/
└── gestione_carichi/
    ├── __init__.py               ← file vuoto obbligatorio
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

Creare il file `__init__.py` vuoto:
```bash
touch /config/apps/gestione_carichi/__init__.py
```

### 2. Configurazione `appdaemon.yaml`

```yaml
secrets: /config/secrets.yaml
appdaemon:
  latitude: XX.XXXXXX          # Latitudine installazione
  longitude: X.XXXXXX          # Longitudine installazione
  elevation: X
  time_zone: Europe/Rome
  plugins:
    HASS:
      type: hass
      token: !env_var SUPERVISOR_TOKEN
    MQTT:
      type: mqtt
      namespace: appdaemon
      client_host: XXX.XXX.XXX.XXX    # IP broker MQTT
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
hadashboard:
```

### 3. Configurazione `apps.yaml`

```yaml
load_manager:
  module: gestione_carichi.load_manager
  class: LoadManager
```

### 4. Configurazione `load_manager_config.yaml`

Editare il file con i propri valori:

- Impostare `power_sensor` con l'entity_id del sensore di potenza
- Impostare `contracted_power` con la potenza contrattuale in Watt
- Impostare `notification_service` con il proprio servizio di notifica HA
- Configurare la lista `devices` con i dispositivi da gestire

### 5. Verifica MQTT

Assicurarsi che il broker MQTT sia raggiungibile dall'host AppDaemon e che le credenziali siano corrette. Il topic `appdaemon/gestione_energia/#` deve essere sottoscritto.

### 6. Riavvio

Riavviare AppDaemon. Verificare nei log la presenza dei messaggi di inizializzazione:

```
Sistema 'Gestione Energia' pronto (Fase Iniziale).
DeviceManager inizializzato con X device.
PowerMonitor inizializzato con sensore: sensor.xxx
StateManager inizializzato: Soglia Gialla XXXW ...
RestoreLogic inizializzato con gestione pause temporali e delay finale
EventLogger inizializzato (Output: MQTT)
NotificationManager inizializzato con servizio: notify.xxx
```

Dopo circa 5 secondi, le entità MQTT appariranno automaticamente in Home Assistant.

---

## Risoluzione Problemi

**Le entità MQTT non appaiono in HA**
Verificare che l'integrazione MQTT sia attiva in HA e che il broker sia raggiungibile. Le entità vengono create 5 secondi dopo l'avvio tramite MQTT Discovery.

**Errore `module 'gestione_carichi.load_manager' not found`**
Verificare che il file `__init__.py` vuoto sia presente nella cartella `gestione_carichi` e che il percorso in `apps.yaml` corrisponda esattamente alla struttura delle cartelle.

**Valori potenza sempre a 0**
Verificare l'entity_id del `power_sensor` in `load_manager_config.yaml` e che il sensore sia disponibile in HA (stato non `unavailable` o `unknown`).

**Il clima non si ripristina nella modalità corretta dopo un riavvio**
Il file `climate_states.json` viene creato automaticamente nella stessa cartella dei moduli. Verificare che AppDaemon abbia i permessi di scrittura sulla cartella `/config/apps/gestione_carichi/`.

**Distacchi ripetuti sullo stesso dispositivo**
Verificare il valore di `exponential_pause_base` e `delay_restore_minutes`. Se il dispositivo viene spento e ripristinato frequentemente, la pausa esponenziale aumenta automaticamente fino a un massimo di 15 minuti.
