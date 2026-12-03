from abc import ABC
from app.services.engine import extract


class Extractor(ABC):
    platform: str

    def resolve(self, url: str) -> dict:
        return extract(url)

    def scan(self, url: str, start: int, end: int) -> dict:
        return extract(url, flat=True, start=start, end=end)
