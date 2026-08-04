from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import logging
import re
from typing import Protocol
from xml.etree import ElementTree

from jobbot.models import Vacancy


logger = logging.getLogger(__name__)


class VacancySource(Protocol):
    def fetch(self) -> list[Vacancy]:
        ...


def _first_number(value: str) -> str:
    match = re.search(r"(\d+)", value or "")
    return match.group(1) if match else value


def _parse_habr_description(text: str) -> tuple[str, str, bool, str]:
    parts = [part.strip() for part in (text or "").split(";") if part.strip()]
    company = ""
    location = ""
    remote = False
    description = text or ""
    for part in parts:
        lower = part.casefold()
        if lower.startswith("компания:"):
            company = part.split(":", 1)[1].strip()
        elif "удал" in lower:
            remote = True
        elif not location and ("моск" in lower or "санкт" in lower or "спб" in lower):
            location = part
    return company, location, remote, description


def _safe_datetime(value: str) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    try:
        return parsedate_to_datetime(value).astimezone(timezone.utc)
    except (TypeError, ValueError):
        try:
            return datetime.fromisoformat(value).astimezone(timezone.utc)
        except ValueError:
            return datetime.now(timezone.utc)


def _extract_trudvsem_contacts(vacancy: dict) -> tuple[str, str, str]:
    company = vacancy.get("company", {}) or {}
    phone = str(vacancy.get("phone", "") or vacancy.get("contact-phone", "") or vacancy.get("contactPhone", "")).strip()
    email = str(vacancy.get("email", "") or vacancy.get("contact-email", "") or vacancy.get("contactEmail", "")).strip()
    person = str(
        vacancy.get("contact-person", "")
        or vacancy.get("contact_person", "")
        or vacancy.get("contactPerson", "")
    ).strip()

    for contact in vacancy.get("contact_list", []) or []:
        contact_type = str(contact.get("contact_type", "")).casefold()
        value = str(contact.get("contact_value", "")).strip()
        if not value:
            continue
        if not phone and ("тел" in contact_type or "phone" in contact_type):
            phone = value
        elif not email and ("поч" in contact_type or "mail" in contact_type or "email" in contact_type):
            email = value

    phone = phone or str(company.get("phone", "")).strip()
    email = email or str(company.get("email", "")).strip()
    return phone, email, person


class HabrSource:
    def __init__(self, session, query: str = "react") -> None:
        self.session = session
        self.query = query

    def fetch(self) -> list[Vacancy]:
        response = self.session.get(
            "https://career.habr.com/vacancies/rss",
            params={"q": self.query, "per_page": 25},
            timeout=20,
        )
        response.raise_for_status()
        root = ElementTree.fromstring(response.text)
        items: list[Vacancy] = []
        for item in root.findall("./channel/item"):
            link = item.findtext("link", "").strip()
            guid = item.findtext("guid", "").strip() or link
            title = item.findtext("title", "").strip()
            description_text = item.findtext("description", "").strip()
            company, location, remote, description = _parse_habr_description(description_text)
            items.append(
                Vacancy(
                    source="habr",
                    external_id=_first_number(guid),
                    title=title,
                    company=company or "Не указано",
                    location=location,
                    remote=remote,
                    salary="",
                    experience="",
                    description=description,
                    url=link,
                    published_at=_safe_datetime(item.findtext("pubDate", "")),
                )
            )
        return items


class TrudvsemSource:
    def __init__(self, session, region_codes: tuple[str, ...]) -> None:
        self.session = session
        self.region_codes = region_codes

    def fetch(self) -> list[Vacancy]:
        items: list[Vacancy] = []
        for region_code in self.region_codes:
            response = self.session.get(
                f"https://opendata.trudvsem.ru/api/v1/vacancies/region/{region_code}",
                timeout=30,
            )
            response.raise_for_status()
            payload = response.json()
            vacancies = payload.get("results", {}).get("vacancies", [])
            for entry in vacancies:
                vacancy = entry.get("vacancy", {})
                external_id = str(vacancy.get("id", "")).strip()
                title = str(vacancy.get("job-name", "")).strip()
                url = str(vacancy.get("vac_url", "")).strip()
                if not external_id or not title or not url:
                    continue
                requirement = vacancy.get("requirement", {}) or {}
                employment = str(vacancy.get("employment", ""))
                remote = "удален" in employment.casefold()
                phone, email, contact_person = _extract_trudvsem_contacts(vacancy)
                items.append(
                    Vacancy(
                        source="trudvsem",
                        external_id=external_id,
                        title=title,
                        company=str(vacancy.get("company", {}).get("name", "")).strip() or "Не указано",
                        location=str(vacancy.get("region", {}).get("name", "")).strip(),
                        remote=remote,
                        salary=str(vacancy.get("salary", "")).strip(),
                        experience=str(requirement.get("experience", "")).strip(),
                        description=str(requirement.get("qualification", "")).strip(),
                        url=url,
                        published_at=_safe_datetime(str(vacancy.get("creation-date", ""))),
                        phone=phone,
                        email=email,
                        contact_person=contact_person,
                    )
                )
        return items


class HHSource:
    def __init__(
        self,
        session,
        queries: tuple[str, ...],
        area_ids: tuple[int, ...] = (1, 2),
        access_token: str = "",
    ) -> None:
        self.session = session
        self.queries = queries
        self.area_ids = area_ids
        self.access_token = access_token

    def fetch(self) -> list[Vacancy]:
        headers = {}
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        vacancies: list[Vacancy] = []
        for query in self.queries:
            for area_id in self.area_ids:
                response = self.session.get(
                    "https://api.hh.ru/vacancies",
                    params={"text": query, "area": area_id, "per_page": 20, "order_by": "publication_time"},
                    headers=headers or None,
                    timeout=20,
                )
                if response.status_code == 403:
                    logger.warning("HH returned 403, skipping query %s for area %s", query, area_id)
                    continue
                response.raise_for_status()
                payload = response.json()
                for item in payload.get("items", []):
                    vacancies.append(
                        Vacancy(
                            source="hh",
                            external_id=str(item.get("id", "")),
                            title=str(item.get("name", "")).strip(),
                            company=str(item.get("employer", {}).get("name", "")).strip() or "Не указано",
                            location=str(item.get("area", {}).get("name", "")).strip(),
                            remote=bool(item.get("schedule", {}).get("id") == "remote"),
                            salary=_format_hh_salary(item.get("salary")),
                            experience=str(item.get("experience", {}).get("name", "")).strip(),
                            description="",
                            url=str(item.get("alternate_url", "")).strip(),
                            published_at=_safe_datetime(str(item.get("published_at", ""))),
                        )
                    )
        return [item for item in vacancies if item.external_id and item.title and item.url]


class SuperJobSource:
    def __init__(self, session, queries: tuple[str, ...], api_key: str, town_ids: tuple[int, ...] = (4, 14)) -> None:
        self.session = session
        self.queries = queries
        self.api_key = api_key
        self.town_ids = town_ids

    def fetch(self) -> list[Vacancy]:
        if not self.api_key:
            return []
        vacancies: list[Vacancy] = []
        headers = {"X-Api-App-Id": self.api_key}
        for query in self.queries:
            for town_id in self.town_ids:
                response = self.session.get(
                    "https://api.superjob.ru/2.0/vacancies/",
                    params={"keyword": query, "town": town_id, "count": 20},
                    headers=headers,
                    timeout=20,
                )
                if response.status_code == 403:
                    logger.warning("SuperJob returned 403, skipping query %s for town %s", query, town_id)
                    continue
                response.raise_for_status()
                payload = response.json()
                for item in payload.get("objects", []):
                    vacancies.append(
                        Vacancy(
                            source="superjob",
                            external_id=str(item.get("id", "")),
                            title=str(item.get("profession", "")).strip(),
                            company=str(item.get("firm_name", "")).strip() or "Не указано",
                            location=str(item.get("town", {}).get("title", "")).strip(),
                            remote="удален" in str(item.get("work_format", "")).casefold(),
                            salary=_format_superjob_salary(item),
                            experience=str(item.get("experience", {}).get("title", "")).strip(),
                            description=str(item.get("candidat", "")).strip(),
                            url=str(item.get("link", "")).strip(),
                            published_at=datetime.fromtimestamp(item.get("date_published", 0), tz=timezone.utc),
                        )
                    )
        return [item for item in vacancies if item.external_id and item.title and item.url]


def _format_hh_salary(value: dict | None) -> str:
    if not value:
        return ""
    salary_from = value.get("from")
    salary_to = value.get("to")
    currency = value.get("currency", "")
    if salary_from and salary_to:
        return f"{salary_from}-{salary_to} {currency}".strip()
    if salary_from:
        return f"от {salary_from} {currency}".strip()
    if salary_to:
        return f"до {salary_to} {currency}".strip()
    return ""


def _format_superjob_salary(item: dict) -> str:
    payment_from = item.get("payment_from")
    payment_to = item.get("payment_to")
    currency = item.get("currency", "")
    if payment_from and payment_to:
        return f"{payment_from}-{payment_to} {currency}".strip()
    if payment_from:
        return f"от {payment_from} {currency}".strip()
    if payment_to:
        return f"до {payment_to} {currency}".strip()
    return ""
