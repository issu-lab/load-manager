# Version: 2.0
import json
import os

class DeviceManager:
    """
    Gestisce tutti i device della configurazione.
    Versione 2.0: Persistenza modalità clima su file JSON per sopravvivere ai riavvii.
    """

    CLIMATE_STATES_FILE = "climate_states.json"

    def __init__(self, hass, config):
        self.hass = hass
        self.config = config
        self.devices = config.get('devices', [])

        # Percorso file persistenza modalità clima (stessa dir dello script)
        current_dir = os.path.dirname(os.path.realpath(__file__))
        self.climate_states_path = os.path.join(current_dir, self.CLIMATE_STATES_FILE)

        # Carica stati clima da file (persiste ai riavvii di AppDaemon)
        self.saved_climate_states = self._load_climate_states()

        self._validate_devices()
        self.hass.log(f"DeviceManager inizializzato con {len(self.devices)} device. Stati clima caricati: {self.saved_climate_states}")

    def _load_climate_states(self):
        """Carica gli stati clima salvati dal file JSON."""
        try:
            if os.path.exists(self.climate_states_path):
                with open(self.climate_states_path, 'r') as f:
                    return json.load(f)
        except Exception as e:
            self.hass.log(f"⚠️ Impossibile caricare climate_states.json: {e}", level="WARNING")
        return {}

    def _save_climate_states(self):
        """Salva gli stati clima su file JSON per persistenza."""
        try:
            with open(self.climate_states_path, 'w') as f:
                json.dump(self.saved_climate_states, f)
        except Exception as e:
            self.hass.log(f"⚠️ Impossibile salvare climate_states.json: {e}", level="WARNING")

    def _validate_devices(self):
        """Valida che tutti i device abbiano i parametri necessari."""
        for device in self.devices:
            required_keys = ['name', 'entity_type', 'priority']
            for key in required_keys:
                if key not in device:
                    raise ValueError(f"Device '{device.get('name', 'UNKNOWN')}' manca parametro: {key}")

    def get_all_devices(self):
        return self.devices

    def is_device_on(self, device):
        """Verifica se il device è attualmente acceso in Home Assistant."""
        entity_id = self._get_control_entity_id(device)
        state = self.hass.get_state(entity_id)
        if device['entity_type'] == 'climate':
            return state not in ['off', 'unavailable', 'unknown']
        return state == 'on'

    def get_device_power(self, device):
        """Restituisce la potenza attuale (o stimata) del device."""
        sensor = device.get('power_sensor')
        if sensor:
            try:
                state = self.hass.get_state(sensor)
                if state not in [None, 'unknown', 'unavailable']:
                    return float(state)
            except (ValueError, TypeError):
                pass

        est_power = device.get('estimated_power', 0)
        if isinstance(est_power, dict) and device['entity_type'] == 'climate':
            entity_id = self._get_control_entity_id(device)
            # Usa modalità salvata (persistente) come riferimento
            mode = self.saved_climate_states.get(entity_id, 'heat')
            return float(est_power.get(mode, est_power.get('heat', 0)))

        return float(est_power)

    def turn_off_device(self, device):
        """Spegne il device in base al tipo."""
        entity_type = device.get('entity_type')
        if entity_type == 'switch':
            return self._turn_off_switch(device)
        elif entity_type == 'climate':
            return self._turn_off_climate(device)
        elif entity_type == 'input_boolean':
            return self._turn_off_input_boolean(device)
        return False

    def turn_on_device(self, device):
        """Accende il device in base al tipo."""
        entity_type = device.get('entity_type')
        if entity_type == 'switch':
            return self._turn_on_switch(device)
        elif entity_type == 'climate':
            return self._turn_on_climate(device)
        elif entity_type == 'input_boolean':
            return self._turn_on_input_boolean(device)
        return False

    def is_device_available(self, device):
        """Verifica se l'entità esiste in HA."""
        entity_id = self._get_control_entity_id(device)
        return self.hass.entity_exists(entity_id)

    def _turn_off_switch(self, device):
        entity_id = device.get('switch')
        try:
            self.hass.call_service('switch/turn_off', entity_id=entity_id)
            return True
        except Exception as e:
            self.hass.log(f"❌ Errore spegnimento switch {entity_id}: {e}", level="ERROR")
            return False

    def _turn_on_switch(self, device):
        entity_id = device.get('switch')
        try:
            self.hass.call_service('switch/turn_on', entity_id=entity_id)
            return True
        except Exception as e:
            self.hass.log(f"❌ Errore accensione switch {entity_id}: {e}", level="ERROR")
            return False

    def _turn_off_climate(self, device):
        entity_id = device.get('climate')
        try:
            current_mode = self.hass.get_state(entity_id)
            # Salva solo se il clima è in uno stato valido (non già spento)
            if current_mode not in ['off', 'unavailable', 'unknown']:
                self.saved_climate_states[entity_id] = current_mode
                self._save_climate_states()
            self.hass.call_service('climate/set_hvac_mode', entity_id=entity_id, hvac_mode='off')
            return True
        except Exception as e:
            self.hass.log(f"❌ Errore spegnimento climate {entity_id}: {e}", level="ERROR")
            return False

    def _turn_on_climate(self, device):
        entity_id = device.get('climate')
        # Usa modalità salvata (persistente ai riavvii), default 'heat'
        saved_mode = self.saved_climate_states.get(entity_id, 'heat')
        try:
            self.hass.call_service('climate/set_hvac_mode', entity_id=entity_id, hvac_mode=saved_mode)
            return True
        except Exception as e:
            self.hass.log(f"❌ Errore accensione climate {entity_id}: {e}", level="ERROR")
            return False

    def _turn_off_input_boolean(self, device):
        entity_id = device.get('input_boolean')
        try:
            self.hass.call_service('input_boolean/turn_off', entity_id=entity_id)
            return True
        except Exception as e:
            self.hass.log(f"❌ Errore spegnimento input_boolean {entity_id}: {e}", level="ERROR")
            return False

    def _turn_on_input_boolean(self, device):
        entity_id = device.get('input_boolean')
        try:
            self.hass.call_service('input_boolean/turn_on', entity_id=entity_id)
            return True
        except Exception as e:
            self.hass.log(f"❌ Errore accensione input_boolean {entity_id}: {e}", level="ERROR")
            return False

    def _get_control_entity_id(self, device):
        """Restituisce l'entity_id univoco del device."""
        entity_type = device.get('entity_type')
        if entity_type == 'switch':
            return device.get('switch')
        elif entity_type == 'climate':
            return device.get('climate')
        elif entity_type == 'input_boolean':
            return device.get('input_boolean')
        return None
