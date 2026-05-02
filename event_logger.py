# Version: 2.0
import json
from datetime import datetime

class EventLogger:
    """
    Sistema di logging per gli eventi di distacco e riaccensione.
    Versione 2.0: Nessuna modifica alla logica, aggiunto numero versione.
    """

    def __init__(self, hass, config):
        self.hass = hass
        self.config = config
        self.ns = "appdaemon"
        self.topic_state = "appdaemon/gestione_energia/state"

        self.max_events = 5
        self.events = []

        self.hass.log("EventLogger inizializzato (Output: MQTT)")

    def log_switch_off(self, device):
        power = self._get_device_power(device)
        event = {
            'timestamp': datetime.now(),
            'type': 'DISTACCO',
            'device': device['name'],
            'priority': device['priority'],
            'power': power
        }
        self._add_event(event)
        self._publish_to_mqtt()
        self.hass.log(f"Evento loggato: {device['name']} STACCATO")

    def log_restore(self, device):
        power = self._get_device_power(device)
        event = {
            'timestamp': datetime.now(),
            'type': 'RIACCENSIONE',
            'device': device['name'],
            'priority': device['priority'],
            'power': power
        }
        self._add_event(event)
        self._publish_to_mqtt()
        self.hass.log(f"Evento loggato: {device['name']} RIACCESO")

    def _get_device_power(self, device):
        if device.get('power_sensor'):
            try:
                state = self.hass.get_state(device['power_sensor'])
                if state not in [None, "unknown", "unavailable"]:
                    return float(state)
            except:
                pass
        est_power = device.get('estimated_power', 0)
        return est_power.get('heat', 0) if isinstance(est_power, dict) else est_power

    def _add_event(self, event):
        self.events.insert(0, event)
        if len(self.events) > self.max_events:
            self.events = self.events[:self.max_events]

    def _format_events(self):
        if not self.events:
            return "Nessun evento registrato"
        lines = []
        for event in self.events:
            timestamp = event['timestamp'].strftime("%H:%M:%S")
            line = f"{timestamp} | {event['type']} | {event['device']} (Prio {event['priority']})"
            lines.append(line)
        return "\n".join(lines)

    def _publish_to_mqtt(self):
        try:
            log_text = self._format_events()
            payload = {"last_event": log_text}
            self.hass.call_service("mqtt/publish", topic=self.topic_state, payload=json.dumps(payload), retain=True, namespace=self.ns)
        except Exception as e:
            self.hass.log(f"Errore invio log MQTT: {e}", level="ERROR")

    def get_last_event_text(self):
        """Restituisce il testo formattato degli eventi."""
        return self._format_events()
