# Version: 2.0

class SwitchOffLogic:
    """
    Logica di supporto per identificare i dispositivi da spegnere.
    Versione 2.0: Aggiunto metodo get_next_to_switch_off, confronto tramite entity_id.
    """

    def __init__(self, hass, device_manager, config):
        self.hass = hass
        self.device_manager = device_manager
        self.config = config

    def get_next_to_switch_off(self, already_switched_off):
        """
        Trova il prossimo dispositivo acceso da spegnere seguendo le priorità.
        Usa entity_id come chiave univoca per il confronto.
        """
        try:
            devices = self._get_devices_sorted_by_priority_desc()

            # Lista degli entity_id già spenti in questo ciclo
            off_entity_ids = [
                self.device_manager._get_control_entity_id(d)
                for d in already_switched_off
            ]

            for device in devices:
                entity_id = self.device_manager._get_control_entity_id(device)

                if entity_id in off_entity_ids:
                    continue

                if self.device_manager.is_device_on(device):
                    self.hass.log(f"🔍 Candidato individuato: {device['name']} ({entity_id}) (Priorità {device['priority']})")
                    return device

            self.hass.log("⚠️ Nessun dispositivo acceso trovato per il distacco.")
            return None

        except Exception as e:
            self.hass.log(f"❌ Errore in get_next_to_switch_off: {e}", level="ERROR")
            return None

    def _get_devices_sorted_by_priority_desc(self):
        """Restituisce i dispositivi ordinati per priorità decrescente (10 prima, 1 ultimo)."""
        devices = self.device_manager.get_all_devices()
        return sorted(devices, key=lambda x: x['priority'], reverse=True)

    def _filter_already_off(self, devices, already_switched_off):
        """Esclude i dispositivi già gestiti dall'app (per entity_id)."""
        off_entity_ids = [
            self.device_manager._get_control_entity_id(d)
            for d in already_switched_off
        ]
        return [
            d for d in devices
            if self.device_manager._get_control_entity_id(d) not in off_entity_ids
        ]
