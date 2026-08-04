from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from html import escape
import re
import unicodedata


SOURCE_LABELS = {
    "habr": "Хабр Карьера",
    "trudvsem": "Работа России",
    "hh": "HeadHunter",
    "superjob": "SuperJob",
}
TARGET_LOCATIONS = ("москва", "санкт петербург", "санкт-петербург", "спб")


def normalize_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value or "").casefold()
    return " ".join(re.findall(r"[a-zа-яё0-9+#.]+", normalized))


def vacancy_fingerprint(title: str, company: str) -> str:
    payload = f"{normalize_text(title)}|{normalize_text(company)}"
    return sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class Vacancy:
    source: str
    external_id: str
    title: str
    company: str
    location: str
    remote: bool
    salary: str
    experience: str
    description: str
    url: str
    published_at: datetime
    phone: str = ""
    email: str = ""
    contact_person: str = ""

    @property
    def source_key(self) -> str:
        return f"{self.source}:{self.external_id}"

    @property
    def fingerprint(self) -> str:
        return vacancy_fingerprint(self.title, self.company)


@dataclass(frozen=True, slots=True)
class TargetCriteria:
    professions: tuple[str, ...] = ("React", "Frontend")
    city: str = "Москва"
    allow_remote: bool = True


def _matches_profession(text: str, professions: tuple[str, ...]) -> bool:
    return any(normalize_text(profession) in text for profession in professions if profession.strip())


def matches_target(vacancy: Vacancy, criteria: TargetCriteria | None = None) -> bool:
    criteria = criteria or TargetCriteria(
        professions=("react", "frontend javascript", "frontend typescript"),
        city="Москва",
        allow_remote=True,
    )
    text = normalize_text(f"{vacancy.title} {vacancy.description}")
    location = normalize_text(vacancy.location)
    if criteria.professions == ("react", "frontend javascript", "frontend typescript"):
        role_matches = "react" in text or (
            "frontend" in text and ("javascript" in text or "typescript" in text)
        )
        location_matches = vacancy.remote or any(item in location for item in TARGET_LOCATIONS)
        return role_matches and location_matches

    role_matches = _matches_profession(text, criteria.professions)
    location_matches = (criteria.allow_remote and vacancy.remote) or normalize_text(criteria.city) in location
    return role_matches and location_matches


def render_vacancy_html(vacancy: Vacancy) -> str:
    lines = [
        f"💼 <b>{escape(vacancy.title)}</b>",
        f"🏢 {escape(vacancy.company or 'Компания не указана')}",
        f"📍 {escape('Удалённо' if vacancy.remote else vacancy.location or 'Не указано')}",
    ]
    if vacancy.salary:
        lines.append(f"💰 {escape(vacancy.salary)}")
    if vacancy.experience:
        lines.append(f"⏰ {escape(vacancy.experience)}")
    if vacancy.phone:
        lines.append(f"☎️ {escape(vacancy.phone)}")
    if vacancy.email:
        lines.append(f"✉️ {escape(vacancy.email)}")
    if vacancy.contact_person:
        lines.append(f"Контакт: {escape(vacancy.contact_person)}")
    if vacancy.description:
        lines.append(f"📝 {escape(vacancy.description[:300])}")
    lines.append(f"Источник: {escape(SOURCE_LABELS.get(vacancy.source, vacancy.source))}")
    lines.append(f'<a href="{escape(vacancy.url, quote=True)}">Подробнее</a>')
    return "\n".join(lines)
