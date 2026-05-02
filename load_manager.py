# Version: 2.2
# Changelog: Import relativi per compatibilità con struttura a sottocartella in AppDaemon 4.x

import appdaemon.plugins.hass.hassapi as hass
import yaml
import os
import json
import datetime
from .switch_off_logic import SwitchOffLogic
from .restore_logic import RestoreLogic
from .state_manager import StateManager
from .power_monitor import PowerMonitor
from .notification_manager import NotificationManager
from .device_manager import DeviceManager
from .event_logger import EventLogger

class LoadManager(hass.Hass):
    def initialize(self):
        self.ns = "appdaemon"
        self.device_id = "gestione_energia"
        self.device_name = "Gestione Energia"
        
        self.config = self._load_config()
        self.device_manager = DeviceManager(self, self.config)
        self.power_monitor = PowerMonitor(self, self.config)
        self.state_manager = StateManager(self, self.config)
        self.switch_off_logic = SwitchOffLogic(self, self.device_manager, self.config)
        self.restore_logic = RestoreLogic(self, self.device_manager, self.config)
        self.notification_manager = NotificationManager(self, self.config)
        self.event_logger = EventLogger(self, self.config)

        self.devices_switched_off = []
        self.is_active = True
        self.startup_counter = 0
        self.startup_limit = 4  # 4 cicli x 5s = 20s per stabilizzare la media

        # Timestamp ultimo distacco per delay_between_switchoff
        self.last_switchoff_time = None

        self.topic_state = f"appdaemon/{self.device_id}/state"
        self.topic_cmd_switch = f"appdaemon/{self.device_id}/cmd/switch"
        
        # Discovery MQTT
        self.run_in(self.pubblica_discovery, 5)
        
        # Listener per lo switch
        self.listen_event(self.on_mqtt_switch, "MQTT_MESSAGE", topic=self.topic_cmd_switch, namespace=self.ns)
        
        interval = self.config.get('loop_interval_seconds', 5)
        self.run_every(self._main_loop, "now", int(interval))
        self.log(f"Sistema '{self.device_name}' pronto (Fase Iniziale). Namespace: {self.ns}")

    def _load_config(self):
        current_dir = os.path.dirname(os.path.realpath(__file__))
        config_path = os.path.join(current_dir, "load_manager_config.yaml")
        with open(config_path, 'r') as stream:
            return yaml.safe_load(stream)

    def _main_loop(self, kwargs):
        # 1. Lettura potenze
        real_p = self.power_monitor.get_current_power()       # Reale, anche negativo
        norm_p = self.power_monitor.get_normalized_power()    # max(0, real), per logica zona rossa e history

        # 2. Aggiorna history con valore normalizzato, poi calcola media
        self.power_monitor.add_to_history(norm_p)
        avg_p = self.power_monitor.get_average_power()        # Media mobile normalizzata, per zona gialla/verde

        # 3. Log unificato con valore reale (anche negativo, mostra produzione FV)
        self.log(f"Potenza Reale: {real_p:.0f}W | Normalizzata: {norm_p:.0f}W | Media: {avg_p:.0f}W")

        if not self.is_active:
            self.pubblica_stato_mqtt({'type': 'off', 'name': 'Disattivato'}, real_p, avg_p)
            return

        # 4. Fase di avvio
        if self.startup_counter < self.startup_limit:
            self.startup_counter += 1
            self.pubblica_stato_mqtt({'type': 'startup', 'name': 'In attivazione'}, real_p, avg_p)
            return

        # 5. Determina zona (rossa su norm_p istantaneo, gialla/verde su avg_p)
        zone = self.state_manager.determine_zone(norm_p, avg_p)

        if zone['type'] == 'red':
            self.state_manager.increment_red_timer()
            if self.state_manager.get_red_timer() >= self.config.get('timer_red_seconds', 10):
                self._switch_off_logic_step()
                self.state_manager.reset_red_timer()
        elif zone['type'] == 'yellow':
            self.state_manager.reset_red_timer()
            self.state_manager.increment_yellow_timer()
            if self.state_manager.get_yellow_timer() >= self.config['timer_yellow_seconds']:
                self._switch_off_logic_step()
                self.state_manager.reset_yellow_timer()
        else:
            # Zona verde
            self.state_manager.reset_red_timer()
            self.state_manager.reset_yellow_timer()
            self._restore_logic_step(avg_p)

        self.pubblica_stato_mqtt(zone, real_p, avg_p)

    def _can_switch_off(self):
        """Verifica se è trascorso il delay minimo tra un distacco e l'altro."""
        delay = self.config.get('delay_between_switchoff', 5)
        if self.last_switchoff_time is None:
            return True
        elapsed = (datetime.datetime.now() - self.last_switchoff_time).total_seconds()
        return elapsed >= delay

    def _switch_off_logic_step(self):
        """Esegue il distacco del carico a priorità più alta rispettando il delay."""
        if not self._can_switch_off():
            self.log("⏳ Delay tra distacchi non ancora trascorso, skip.")
            return

        device = self.switch_off_logic.get_next_to_switch_off(self.devices_switched_off)
        if device:
            success = self.device_manager.turn_off_device(device)
            if success:
                if device not in self.devices_switched_off:
                    self.devices_switched_off.append(device)
                    self.last_switchoff_time = datetime.datetime.now()
                    self.restore_logic.report_switch_off(device)
                    self.notification_manager.notify_switch_off(device)
                    self.event_logger.log_switch_off(device)
                    self.log(f"Distacco: {device['name']} spento")

    def _restore_logic_step(self, current_power):
        """Tenta il ripristino in ordine LIFO (ultimo spento = primo ripristinato)."""
        if not self.devices_switched_off:
            return

        device = self.devices_switched_off[-1]

        # Se già fisicamente acceso (es. riacceso manualmente), rimuove dalla lista
        if self.device_manager.is_device_on(device):
            entity_id = self.device_manager._get_control_entity_id(device)
            self.log(f"ℹ️ {device['name']} ({entity_id}) già acceso, rimosso dalla lista senza intervento.")
            self.devices_switched_off.pop()
            self.restore_logic.clear_device_history(entity_id)
            return

        if self.restore_logic.is_safe_to_restore(device, current_power):
            success = self.device_manager.turn_on_device(device)
            if success:
                self.devices_switched_off.pop()
                self.notification_manager.notify_restore(device)
                self.event_logger.log_restore(device)
                entity_id = self.device_manager._get_control_entity_id(device)
                self.restore_logic.clear_device_history(entity_id)
                self.log(f"Ripristino: {device['name']} riacceso")

    def pubblica_discovery(self, kwargs):
        device_info = {"identifiers": [self.device_id], "name": self.device_name, "manufacturer": "AppDaemon"}
        
        # Switch ON/OFF sistema
        self.call_service("mqtt/publish", topic=f"homeassistant/switch/{self.device_id}/config", namespace=self.ns, retain=True, payload=json.dumps({
            "name": "Automazione Carichi", "unique_id": f"{self.device_id}_switch",
            "state_topic": self.topic_state, "command_topic": self.topic_cmd_switch,
            "payload_on": "ON", "payload_off": "OFF", "value_template": "{{ value_json.system_status }}",
            "icon": "mdi:power-settings", "device": device_info
        }))
        # Sensore Stato
        self.call_service("mqtt/publish", topic=f"homeassistant/sensor/{self.device_id}_z/config", namespace=self.ns, retain=True, payload=json.dumps({
            "name": "Stato Carico", "unique_id": f"{self.device_id}_zone",
            "state_topic": self.topic_state, "value_template": "{{ value_json.zone_text }}",
            "device": device_info
        }))
        # Sensore Potenza Media
        self.call_service("mqtt/publish", topic=f"homeassistant/sensor/{self.device_id}_p/config", namespace=self.ns, retain=True, payload=json.dumps({
            "name": "Potenza Media Mobile", "unique_id": f"{self.device_id}_avg_power",
            "state_topic": self.topic_state, "unit_of_measurement": "W",
            "value_template": "{{ value_json.average_power }}", "device": device_info
        }))
        # Sensore Potenza Reale
        self.call_service("mqtt/publish", topic=f"homeassistant/sensor/{self.device_id}_rp/config", namespace=self.ns, retain=True, payload=json.dumps({
            "name": "Potenza Reale", "unique_id": f"{self.device_id}_real_power",
            "state_topic": self.topic_state, "unit_of_measurement": "W",
            "value_template": "{{ value_json.real_power }}", "device": device_info
        }))
        # Sensore Registro Eventi
        self.call_service("mqtt/publish", topic=f"homeassistant/sensor/{self.device_id}_e/config", namespace=self.ns, retain=True, payload=json.dumps({
            "name": "Registro Eventi", "unique_id": f"{self.device_id}_events",
            "state_topic": self.topic_state, "value_template": "{{ value_json.last_event }}",
            "icon": "mdi:history", "device": device_info
        }))

    def pubblica_stato_mqtt(self, zone, real_p, avg_p):
        """Pubblica lo stato completo su MQTT inclusa la potenza reale."""
        if zone['type'] == 'startup':
            state_text = f"⚪ In attivazione... ({self.startup_counter}/{self.startup_limit})"
        elif zone['type'] == 'off':
            state_text = "⚪ Sistema Disattivato"
        elif zone['type'] == 'green':
            state_text = f"🟢 Online - {avg_p:.0f}W"
        elif zone['type'] == 'yellow':
            timer = self.state_manager.get_yellow_timer()
            state_text = f"🟡 Attenzione ({timer}s) - {avg_p:.0f}W"
        else:
            state_text = f"🔴 Sovraccarico - {avg_p:.0f}W"

        payload = {
            "system_status": "ON" if self.is_active else "OFF",
            "zone_text": state_text,
            "average_power": round(avg_p, 1),
            "real_power": round(real_p, 1),
            "zone_type": zone.get('type', 'green'),
            "last_event": self.event_logger.get_last_event_text()
        }
        self.call_service("mqtt/publish", topic=self.topic_state, payload=json.dumps(payload), retain=True, namespace=self.ns)

    def on_mqtt_switch(self, event_name, data, kwargs):
        payload = data.get("payload", "").upper()
        self.is_active = (payload == "ON")
        self.log(f"Sistema {'ABILITATO' if self.is_active else 'DISABILITATO'} via MQTT")
        avg_p = self.power_monitor.get_average_power() or 0
        real_p = self.power_monitor.get_current_power() or 0
        self.pubblica_stato_mqtt({'type': 'green' if self.is_active else 'off'}, real_p, avg_p)
