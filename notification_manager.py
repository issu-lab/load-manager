# Version: 2.0

class NotificationManager:
    """
    Gestisce le notifiche su Home Assistant.
    Versione 2.0: Fallback generico notify.notify invece di my_phone hardcoded.
    """

    def __init__(self, hass, config):
        self.hass = hass
        self.config = config
        # Servizio letto dallo YAML, fallback al servizio generico di HA
        self.notification_service = config.get('notification_service', 'notify.notify')
        self.hass.log(f"NotificationManager inizializzato con servizio: {self.notification_service}")

    def notify_switch_off(self, device):
        """Invia notifica quando un device viene staccato."""
        try:
            message = (
                f"⚠️ DEVICE STACCATO\n"
                f"Nome: {device['name']}\n"
                f"Priorita': {device['priority']}"
            )
            title = "Gestione Carichi - Distacco"
            self._send_notification(title, message)
            self.hass.log(f"✉️ Notifica inviata: {device['name']} staccato")
        except Exception as e:
            self.hass.log(f"❌ Errore invio notifica distacco: {e}", level="ERROR")

    def notify_restore(self, device):
        """Invia notifica quando un device viene riacceso."""
        try:
            message = (
                f"✅ DEVICE RIACCESO\n"
                f"Nome: {device['name']}\n"
                f"Priorita': {device['priority']}"
            )
            title = "Gestione Carichi - Riaccensione"
            self._send_notification(title, message)
            self.hass.log(f"✉️ Notifica inviata: {device['name']} riacceso")
        except Exception as e:
            self.hass.log(f"❌ Errore invio notifica restore: {e}", level="ERROR")

    def notify_info(self, title, message):
        """Invia una notifica informativa generica."""
        try:
            self._send_notification(title, message)
        except Exception as e:
            self.hass.log(f"❌ Errore invio notifica info: {e}", level="ERROR")

    def _send_notification(self, title, message):
        """Invia una notifica al servizio configurato."""
        try:
            # Converte 'notify.my_phone' -> 'notify/my_phone'
            parts = self.notification_service.split('.')
            if len(parts) == 2:
                service_call = f"{parts[0]}/{parts[1]}"
            else:
                service_call = 'notify/notify'

            self.hass.call_service(service_call, title=title, message=message)
        except Exception as e:
            self.hass.log(f"⚠️ Servizio notifiche '{self.notification_service}' non raggiungibile: {e}", level="WARNING")
