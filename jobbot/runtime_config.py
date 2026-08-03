from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


DEFAULT_PROFESSIONS = ("Сварщик", "Упаковщик", "Слесарь", "моляр по дереву", "Грузчик")
DEFAULT_CITY = "Санкт-Петербург"


@dataclass(frozen=True, slots=True)
class RuntimeConfig:
    professions: tuple[str, ...]
    city: str

    @classmethod
    def default(cls) -> "RuntimeConfig":
        return cls(professions=DEFAULT_PROFESSIONS, city=DEFAULT_CITY)

    @classmethod
    def from_user_input(cls, professions_line: str, city: str) -> "RuntimeConfig":
        professions = tuple(item.strip() for item in professions_line.split(",") if item.strip())
        if not professions:
            professions = DEFAULT_PROFESSIONS
        return cls(professions=professions, city=city.strip() or DEFAULT_CITY)

    def to_dict(self) -> dict[str, object]:
        return {"professions": list(self.professions), "city": self.city}

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "RuntimeConfig":
        professions = payload.get("professions", DEFAULT_PROFESSIONS)
        if not isinstance(professions, list):
            professions = list(DEFAULT_PROFESSIONS)
        clean_professions = tuple(str(item).strip() for item in professions if str(item).strip())
        city = str(payload.get("city", DEFAULT_CITY)).strip() or DEFAULT_CITY
        return cls(professions=clean_professions or DEFAULT_PROFESSIONS, city=city)


class RuntimeConfigStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def load(self) -> RuntimeConfig:
        if not self.path.exists():
            return RuntimeConfig.default()
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return RuntimeConfig.default()
        if not isinstance(payload, dict):
            return RuntimeConfig.default()
        return RuntimeConfig.from_dict(payload)

    def save(self, config: RuntimeConfig) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=self.path.parent) as handle:
            json.dump(config.to_dict(), handle, ensure_ascii=False, indent=2)
            temp_path = handle.name
        os.replace(temp_path, self.path)
