# Version: 2.0
import datetime

class RestoreLogic:
    """
    Implementa la logica intelligente di riaccensione device.
    Versione 2.0: Chiavi migrate a entity_id, delay_restore_minutes come attesa
                  finale dopo che tutte le condizioni sono soddisfatte.
    """

    def __init__(self, hass, device_manager, config):
        self.hass = hass
        self.device_manager = device_manager
        self.config = config

        # {entity_id: {'count': X, 'timestamp': Y}}
        self.rejection_history = {}

        # {entity_id: timestamp} — momento in cui tutte le condizioni sono soddisfatte
        # usato per il delay finale prima del ripristino
        self.ready_since = {}

        self.hass.log("RestoreLogic inizializzato con gestione pause temporali e delay finale")

    def is_safe_to_restore(self, device, current_power):
        """
        Verifica se è sicuro riaccendere.
        Sequenza: 1) Pausa esponenziale -> 2) Potenza disponibile -> 3) Delay finale
        """
        try:
            entity_id = self.device_manager._get_control_entity_id(device)
            now = datetime.datetime.now()

            # 1. VERIFICA PAUSA ESPONENZIALE
            if entity_id in self.rejection_history:
                last_off_data = self.rejection_history[entity_id]
                last_off_time = last_off_data['timestamp']
                off_count = last_off_data['count']

                exp_pause_seconds = self._calculate_exponential_pause(off_count)
                seconds_passed = (now - last_off_time).total_seconds()

                if seconds_passed < exp_pause_seconds:
                    return False

            # 2. VERIFICA POTENZA DISPONIBILE
            available_power = self.config['contracted_power'] - current_power
            device_power = self.device_manager.get_device_power(device)

            if device_power > available_power:
                # Condizioni non soddisfatte: reset del timer ready_since
                if entity_id in self.ready_since:
                    del self.ready_since[entity_id]
                return False

            # 3. DELAY FINALE FISSO (delay_restore_minutes)
            delay_seconds = self.config.get('delay_restore_minutes', 1) * 60

            if entity_id not in self.ready_since:
                # Prima volta che le condizioni sono soddisfatte: avvia il timer
                self.ready_since[entity_id] = now
                self.hass.log(f"⏳ Condizioni OK per {device['name']} ({entity_id}): attendo {self.config.get('delay_restore_minutes', 1)} min prima del ripristino.")
                return False

            elapsed_ready = (now - self.ready_since[entity_id]).total_seconds()
            if elapsed_ready < delay_seconds:
                return False

            self.hass.log(f"✅ Safe Restore {device['name']} ({entity_id}): Disponibili {available_power:.0f}W, Richiesti {device_power:.0f}W, Delay trascorso.")
            return True

        except Exception as e:
            self.hass.log(f"❌ Errore verifica restore: {e}", level="ERROR")
            return False

    def report_switch_off(self, device):
        """Registra lo spegnimento per calcolare le pause future."""
        entity_id = self.device_manager._get_control_entity_id(device)
        now = datetime.datetime.now()

        # Reset del timer ready_since ad ogni nuovo distacco
        if entity_id in self.ready_since:
            del self.ready_since[entity_id]

        if entity_id not in self.rejection_history:
            self.rejection_history[entity_id] = {'count': 1, 'timestamp': now}
        else:
            self.rejection_history[entity_id]['count'] += 1
            self.rejection_history[entity_id]['timestamp'] = now

        self.hass.log(f"⚠️ Distacco registrato per {device['name']} ({entity_id}): tentativo #{self.rejection_history[entity_id]['count']}")

    def clear_device_history(self, entity_id):
        """Reset della cronologia e del timer delay finale."""
        if entity_id in self.rejection_history:
            del self.rejection_history[entity_id]
        if entity_id in self.ready_since:
            del self.ready_since[entity_id]

    def _calculate_exponential_pause(self, switch_off_count):
        """Calcola la pausa esponenziale: base * 2^(count-1), max 900s."""
        base_pause = self.config.get('exponential_pause_base', 5)
        pause = base_pause * (2 ** (switch_off_count - 1))
        return min(pause, 900)
