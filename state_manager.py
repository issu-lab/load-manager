# Version: 2.1
# Changelog: Zona rossa ora usa normalized_power istantaneo con timer cortissimo
#            (timer_red_seconds, configurabile in YAML, default 10s).
#            Zona gialla e verde continuano ad usare la media mobile.

class StateManager:
    """
    Gestisce lo stato del sistema diviso in tre zone.
    Versione 2.1: Zona rossa con timer breve su valore istantaneo normalizzato.
                  Zona gialla/verde su media mobile.
    """

    def __init__(self, hass, config):
        self.hass = hass
        self.config = config

        self.contracted_power = config['contracted_power']
        self.yellow_threshold = self.contracted_power * 1.10
        self.red_threshold = self.contracted_power * 1.33

        # Isteresi per evitare oscillazioni sui confini di zona
        self.hysteresis = 50.0

        # Timer zona gialla (su media, es. 100s)
        self.yellow_timer = 0
        self.yellow_timer_max = config['timer_yellow_seconds']

        # Timer zona rossa (su istantaneo, es. 10s)
        self.red_timer = 0
        self.red_timer_max = config.get('timer_red_seconds', 10)

        self.loop_interval = config.get('loop_interval_seconds', 5)

        self.current_zone = 'green'

        self.hass.log(
            f"StateManager inizializzato: "
            f"Soglia Gialla {self.yellow_threshold}W (timer {self.yellow_timer_max}s), "
            f"Rossa {self.red_threshold}W (timer {self.red_timer_max}s), "
            f"Isteresi {self.hysteresis}W"
        )

    def determine_zone(self, normalized_power, average_power):
        """
        Determina la zona attuale.
        - Zona rossa: usa normalized_power istantaneo con timer breve
        - Zona gialla/verde: usa average_power con isteresi
        """
        # --- ZONA ROSSA (su istantaneo normalizzato) ---
        if normalized_power > self.red_threshold:
            self.current_zone = 'red'
            return {'type': 'red', 'name': 'Rossa', 'current_power': normalized_power, 'yellow_timer': self.yellow_timer, 'red_timer': self.red_timer}

        # Rientro dalla zona rossa con isteresi
        if self.current_zone == 'red' and normalized_power > (self.red_threshold - self.hysteresis):
            return {'type': 'red', 'name': 'Rossa (rientro)', 'current_power': normalized_power, 'yellow_timer': self.yellow_timer, 'red_timer': self.red_timer}

        # --- ZONA GIALLA (su media) ---
        if average_power > self.yellow_threshold:
            self.current_zone = 'yellow'
            return {'type': 'yellow', 'name': 'Gialla', 'current_power': average_power, 'yellow_timer': self.yellow_timer, 'red_timer': self.red_timer}

        # Rientro dalla zona gialla con isteresi
        if self.current_zone == 'yellow' and average_power > (self.yellow_threshold - self.hysteresis):
            return {'type': 'yellow', 'name': 'Gialla (rientro)', 'current_power': average_power, 'yellow_timer': self.yellow_timer, 'red_timer': self.red_timer}

        # --- ZONA VERDE ---
        self.current_zone = 'green'
        return {'type': 'green', 'name': 'Verde', 'current_power': average_power, 'yellow_timer': self.yellow_timer, 'red_timer': self.red_timer}

    def increment_yellow_timer(self):
        self.yellow_timer += self.loop_interval
        if self.yellow_timer > self.yellow_timer_max:
            self.yellow_timer = self.yellow_timer_max

    def reset_yellow_timer(self):
        if self.yellow_timer > 0:
            self.yellow_timer = 0

    def get_yellow_timer(self):
        return self.yellow_timer

    def increment_red_timer(self):
        self.red_timer += self.loop_interval
        if self.red_timer > self.red_timer_max:
            self.red_timer = self.red_timer_max

    def reset_red_timer(self):
        if self.red_timer > 0:
            self.red_timer = 0

    def get_red_timer(self):
        return self.red_timer
