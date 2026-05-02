# Version: 2.1
# Changelog: Aggiunto get_normalized_power() per tagliare i negativi.
#            get_current_power() restituisce sempre il valore reale anche negativo.
#            La history viene alimentata con valori normalizzati (mai negativi).

class PowerMonitor:
    """
    Legge la potenza attuale dal sensore di potenza configurato.
    Versione 2.1: Separazione real_power / normalized_power / average_power.
    """

    def __init__(self, hass, config):
        self.hass = hass
        self.config = config
        self.power_sensor = config.get('power_sensor')

        if not self.power_sensor:
            raise ValueError("Errore: 'power_sensor' non configurato.")

        self.power_history = []
        self.history_size = 4  # 4 valori = ~20 secondi con loop a 5s

        self._last_real_power = 0.0

        self.hass.log(f"PowerMonitor inizializzato con sensore: {self.power_sensor}")

    def get_current_power(self):
        """
        Restituisce la potenza REALE dal sensore, anche negativa (produzione FV).
        Usato per log e dashboard MQTT.
        """
        try:
            state = self.hass.get_state(self.power_sensor)
            if state in [None, "unknown", "unavailable"]:
                return self._last_real_power

            value = float(state)
            self._last_real_power = value
            return value
        except:
            return self._last_real_power

    def get_normalized_power(self):
        """
        Restituisce la potenza normalizzata: max(0, real_power).
        Usato per zona rossa istantanea e per alimentare la history.
        Con fotovoltaico in produzione restituisce 0, mai negativo.
        """
        return max(0.0, self.get_current_power())

    def get_average_power(self):
        """
        Restituisce la media mobile dei valori normalizzati.
        Usato per zona gialla e verde.
        """
        if not self.power_history:
            return self.get_normalized_power()
        return sum(self.power_history) / len(self.power_history)

    def add_to_history(self, value):
        """Aggiunge un valore normalizzato alla history."""
        self.power_history.append(value)
        if len(self.power_history) > self.history_size:
            self.power_history.pop(0)

    def _get_last_known_power(self):
        """Fallback in caso di errore del sensore."""
        if self.power_history:
            return self.power_history[-1]
        return 0.0
