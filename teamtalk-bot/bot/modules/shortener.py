import logging


from bot.config.models import ShorteningModel


class Shortener:
    def __init__(self, config: ShorteningModel) -> None:
        self.shorten_links = config.shorten_links
        try:
            # Sona: pyshorteners isn't packaged for NixOS, so link
            # shortening is only there if it happens to be installed.
            import pyshorteners
        except ImportError:
            logging.warning("pyshorteners isn't installed; links are sent in full")
            self.shorten_links = False
            self.shortener = None
            self.shorten_service = None
            return
        self.shortener = pyshorteners.Shortener(**config.service_params)
        if config.service not in self.shortener.available_shorteners:
            logging.error("Unknown shortener service, this feature will be disabled")
            self.shorten_links = False
        self.shorten_service = getattr(self.shortener, config.service, None)

    def get(self, url: str) -> str:
        try:
            if self.shorten_links:
                return self.shorten_service.short(url)
        except Exception:
            logging.error("", exc_info=True)
            self.shorten_links = False
        return url
