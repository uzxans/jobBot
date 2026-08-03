# Multisource Vacancy Bot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Telegram bot that posts one fresh React/Frontend vacancy at 10:00, 12:00, 14:00, 16:00, 18:00, and 20:00 Europe/Moscow using Habr Career, Работа России, HeadHunter, and optional SuperJob sources.

**Architecture:** Normalize every source into a shared immutable `Vacancy` model, aggregate sources independently, filter and deduplicate candidates, then publish one candidate through a stateful publication service. A timezone-aware scheduler invokes the same publication cycle at six fixed daily slots; `--run-once` and `--dry-run` reuse that cycle.

**Tech Stack:** Python 3.11+, `requests`, `python-telegram-bot`, `schedule`, `python-dotenv`, `pytz`, standard-library XML/JSON/dataclasses/unittest.

## Global Constraints

- Target roles are React, React JS, and Frontend vacancies that mention React or combine Frontend with JavaScript/TypeScript.
- Accepted locations are Moscow, Saint Petersburg, and explicitly remote vacancies.
- Post at `10:00,12:00,14:00,16:00,18:00,20:00` in `Europe/Moscow`; never catch up missed slots.
- Publish at most one vacancy per slot and never fabricate or repeat a vacancy to fill a slot.
- One source failure must not prevent candidates from other sources.
- Mark a vacancy sent only after Telegram confirms successful delivery.
- Keep sent history for 90 days and migrate the existing date-to-ID JSON format.
- Store secrets only in `.env`; ignore `.env`, `token.json`, and publication state.
- This directory is not currently a Git repository. Replace each commit checkpoint with a verification/status checkpoint unless the user initializes Git.

---

## File Map

- `jobbot/models.py`: shared vacancy model, fingerprinting, filtering, and HTML rendering.
- `jobbot/http.py`: retry-configured HTTP session shared by sources.
- `jobbot/sources.py`: Habr RSS, Работа России, HH, and optional SuperJob adapters.
- `jobbot/storage.py`: 90-day sent history, legacy migration, and atomic persistence.
- `jobbot/service.py`: aggregation, ranking, dry-run, Telegram publication, and success-only recording.
- `jobbot/settings.py`: validated environment configuration.
- `jobbot/scheduler.py`: timezone-aware six-slot scheduler.
- `jobbot/__init__.py`: package marker and public version.
- `bot.py`: CLI entry point and dependency wiring.
- `get_token.py`: safe HH authorization-code/refresh helper using environment secrets.
- `tests/`: behavior tests for every unit and boundary.
- `.env.example`, `.gitignore`, `README.md`, `requirements.txt`: secure setup and operation.

---

### Task 1: Normalized Vacancy Model, Filtering, and Telegram Rendering

**Files:**
- Create: `jobbot/__init__.py`
- Create: `jobbot/models.py`
- Create: `tests/__init__.py`
- Create: `tests/test_models.py`

**Interfaces:**
- Consumes: no project interfaces.
- Produces: `Vacancy`, `normalize_text(value)`, `vacancy_fingerprint(title, company)`, `matches_target(vacancy)`, and `render_vacancy_html(vacancy)`.

- [ ] **Step 1: Write failing model tests**

```python
# tests/test_models.py
import unittest
from datetime import datetime, timezone

from jobbot.models import Vacancy, matches_target, render_vacancy_html


def vacancy(**overrides):
    values = {
        "source": "habr",
        "external_id": "42",
        "title": "React Frontend Developer",
        "company": "A & B",
        "location": "Москва",
        "remote": False,
        "salary": "от 200 000 ₽",
        "experience": "Middle",
        "description": "React <TypeScript>",
        "url": "https://example.test/vacancy/42?a=1&b=2",
        "published_at": datetime(2026, 8, 3, 7, tzinfo=timezone.utc),
    }
    values.update(overrides)
    return Vacancy(**values)


class VacancyModelTests(unittest.TestCase):
    def test_fingerprint_matches_cross_source_duplicate(self):
        first = vacancy(source="habr", external_id="1")
        second = vacancy(source="hh", external_id="99", title=" react  frontend developer ", company="A&B")
        self.assertEqual(first.fingerprint, second.fingerprint)

    def test_filter_accepts_target_city_and_react(self):
        self.assertTrue(matches_target(vacancy()))

    def test_filter_accepts_remote_frontend_typescript(self):
        item = vacancy(title="Frontend developer", description="TypeScript", location="", remote=True)
        self.assertTrue(matches_target(item))

    def test_filter_rejects_unrelated_role(self):
        self.assertFalse(matches_target(vacancy(title="Бухгалтер", description="1С")))

    def test_filter_rejects_non_target_location(self):
        self.assertFalse(matches_target(vacancy(location="Казань", remote=False)))

    def test_renderer_escapes_untrusted_fields_and_url(self):
        message = render_vacancy_html(vacancy())
        self.assertIn("A &amp; B", message)
        self.assertIn("React &lt;TypeScript&gt;", message)
        self.assertIn("a=1&amp;b=2", message)
        self.assertIn("Источник: Хабр Карьера", message)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Verify RED**

Run: `venv/bin/python -m unittest tests.test_models -v`

Expected: import failure for missing `jobbot.models`.

- [ ] **Step 3: Implement the minimal model**

```python
# jobbot/models.py
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from html import escape
import re
import unicodedata

SOURCE_LABELS = {"habr": "Хабр Карьера", "trudvsem": "Работа России", "hh": "HeadHunter", "superjob": "SuperJob"}
TARGET_LOCATIONS = ("москва", "санкт петербург", "санкт-петербург", "спб")


def normalize_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").casefold()
    return " ".join(re.findall(r"[a-zа-яё0-9+#.]+", value))


def vacancy_fingerprint(title: str, company: str) -> str:
    raw = f"{normalize_text(title)}|{normalize_text(company)}"
    return sha256(raw.encode("utf-8")).hexdigest()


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

    @property
    def source_key(self) -> str:
        return f"{self.source}:{self.external_id}"

    @property
    def fingerprint(self) -> str:
        return vacancy_fingerprint(self.title, self.company)


def matches_target(vacancy: Vacancy) -> bool:
    text = normalize_text(f"{vacancy.title} {vacancy.description}")
    role_ok = "react" in text or ("frontend" in text and ("javascript" in text or "typescript" in text))
    location = normalize_text(vacancy.location)
    location_ok = vacancy.remote or any(item in location for item in TARGET_LOCATIONS)
    return role_ok and location_ok


def render_vacancy_html(vacancy: Vacancy) -> str:
    fields = [
        f"💼 <b>{escape(vacancy.title)}</b>",
        f"🏢 {escape(vacancy.company or 'Компания не указана')}",
        f"📍 {escape('Удалённо' if vacancy.remote else vacancy.location or 'Не указано')}",
    ]
    if vacancy.salary:
        fields.append(f"💰 {escape(vacancy.salary)}")
    if vacancy.experience:
        fields.append(f"⏰ {escape(vacancy.experience)}")
    if vacancy.description:
        fields.append(f"\n📝 {escape(vacancy.description[:300])}")
    fields.append(f"\nИсточник: {escape(SOURCE_LABELS.get(vacancy.source, vacancy.source))}")
    fields.append(f'<a href="{escape(vacancy.url, quote=True)}">Подробнее</a>')
    return "\n".join(fields)
```

Create `jobbot/__init__.py` with `__version__ = "2.0.0"` and an empty `tests/__init__.py`.

- [ ] **Step 4: Verify GREEN**

Run: `venv/bin/python -m unittest tests.test_models -v`

Expected: 6 tests pass.

- [ ] **Step 5: Checkpoint**

Run: `find jobbot tests -maxdepth 2 -type f -print`

Expected: package and model test files are present. Do not commit because the directory has no `.git` repository.

---

### Task 2: Public Habr Career and Работа России Sources

**Files:**
- Create: `jobbot/http.py`
- Create: `jobbot/sources.py`
- Create: `tests/test_public_sources.py`

**Interfaces:**
- Consumes: `Vacancy` from Task 1.
- Produces: `build_http_session()`, `VacancySource` protocol, `HabrSource.fetch()`, and `TrudvsemSource.fetch()`.

- [ ] **Step 1: Write failing adapter tests using recorded minimal payloads**

```python
# tests/test_public_sources.py
import unittest
from unittest.mock import Mock

from jobbot.sources import HabrSource, TrudvsemSource


class PublicSourceTests(unittest.TestCase):
    def test_habr_normalizes_rss_item(self):
        response = Mock(status_code=200, text="""<?xml version='1.0'?><rss><channel><item>
          <guid>https://career.habr.com/vacancies/100</guid><title>React developer</title>
          <link>https://career.habr.com/vacancies/100</link>
          <description>Компания: Acme; Москва; Можно удалённо; TypeScript</description>
          <pubDate>Mon, 03 Aug 2026 07:00:00 +0000</pubDate>
        </item></channel></rss>""")
        response.raise_for_status.return_value = None
        session = Mock(); session.get.return_value = response
        items = HabrSource(session).fetch()
        self.assertEqual(items[0].source_key, "habr:100")
        self.assertTrue(items[0].remote)
        self.assertEqual(items[0].title, "React developer")

    def test_trudvsem_normalizes_api_item(self):
        response = Mock(status_code=200)
        response.raise_for_status.return_value = None
        response.json.return_value = {"results": {"vacancies": [{"vacancy": {
            "id": "abc", "job-name": "Frontend React разработчик",
            "company": {"name": "ООО Пример"}, "region": {"name": "Город Москва"},
            "salary": "от 180000", "requirement": {"experience": "2 года", "qualification": "TypeScript"},
            "vac_url": "https://trudvsem.ru/vacancy/abc", "creation-date": "2026-08-03T10:00:00+0300",
            "workplace": {"is_mobility_program": False}, "employment": "Удаленная"
        }}]}}
        session = Mock(); session.get.return_value = response
        items = TrudvsemSource(session, region_codes=("7700000000000",)).fetch()
        self.assertEqual(items[0].source_key, "trudvsem:abc")
        self.assertEqual(items[0].company, "ООО Пример")
        self.assertTrue(items[0].remote)

    def test_trudvsem_skips_malformed_item(self):
        response = Mock(status_code=200)
        response.raise_for_status.return_value = None
        response.json.return_value = {"results": {"vacancies": [{"vacancy": {"id": "broken"}}]}}
        session = Mock(); session.get.return_value = response
        self.assertEqual(TrudvsemSource(session, region_codes=("77",)).fetch(), [])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Verify RED**

Run: `venv/bin/python -m unittest tests.test_public_sources -v`

Expected: import failure for missing `jobbot.sources`.

- [ ] **Step 3: Implement retry session and public adapters**

`build_http_session()` must configure `Retry(total=2, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504), allowed_methods=("GET",), raise_on_status=False)` and set `User-Agent`, `HH-User-Agent`, and `Accept` headers.

`HabrSource.fetch()` must request `https://career.habr.com/vacancies/rss` with `q=React`, parse `item` nodes with `xml.etree.ElementTree`, derive the numeric ID from `guid`/`link`, strip HTML from description, parse RFC 2822 dates using `email.utils.parsedate_to_datetime`, and return only structurally valid `Vacancy` objects.

`TrudvsemSource.fetch()` must request `https://opendata.trudvsem.ru/api/v1/vacancies/region/{code}` once for each configured code (`7700000000000` and `7800000000000`), parse `results.vacancies[*].vacancy`, infer remote status from normalized employment/schedule/address text, and skip records missing ID, title, URL, or a parseable creation date.

Both adapters use a 20-second timeout and call `raise_for_status()` for non-success HTTP responses.

- [ ] **Step 4: Verify GREEN**

Run: `venv/bin/python -m unittest tests.test_public_sources -v`

Expected: 3 tests pass.

- [ ] **Step 5: Checkpoint**

Run: `venv/bin/python -m unittest tests.test_models tests.test_public_sources -v`

Expected: 9 tests pass.

---

### Task 3: HeadHunter and Optional SuperJob Sources

**Files:**
- Modify: `jobbot/sources.py`
- Replace: `hh_auth.py`
- Replace: `get_token.py`
- Create: `tests/test_authenticated_sources.py`

**Interfaces:**
- Consumes: `VacancySource`, `Vacancy`, and the shared `requests.Session`.
- Produces: `SourceBlocked`, `HHSource.fetch()`, `SuperJobSource.fetch()`, `TokenStore.get_access_token()`, and `TokenStore.refresh()`.

- [ ] **Step 1: Write failing authenticated-source tests**

```python
# tests/test_authenticated_sources.py
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from jobbot.sources import HHSource, SourceBlocked, SuperJobSource
from hh_auth import TokenStore


class AuthenticatedSourceTests(unittest.TestCase):
    def test_hh_403_raises_blocked_with_request_id_without_retry(self):
        response = Mock(status_code=403)
        response.json.return_value = {"errors": [{"type": "forbidden"}], "request_id": "req-7"}
        session = Mock(); session.get.return_value = response
        with self.assertRaisesRegex(SourceBlocked, "req-7"):
            HHSource(session, access_token="token").fetch()
        session.get.assert_called_once()

    def test_hh_normalizes_search_item(self):
        response = Mock(status_code=200)
        response.json.return_value = {"items": [{
            "id": "77", "name": "React developer", "employer": {"name": "Acme"},
            "area": {"name": "Санкт-Петербург"}, "salary": {"from": 200000, "to": None, "currency": "RUR"},
            "experience": {"name": "От 1 года"}, "snippet": {"requirement": "TypeScript"},
            "alternate_url": "https://hh.ru/vacancy/77", "published_at": "2026-08-03T10:00:00+0300",
            "work_format": [{"id": "REMOTE", "name": "Удалённо"}]
        }]}
        session = Mock(); session.get.return_value = response
        item = HHSource(session, access_token="token").fetch()[0]
        self.assertEqual(item.source_key, "hh:77")
        self.assertTrue(item.remote)

    def test_superjob_is_disabled_without_key(self):
        session = Mock()
        self.assertEqual(SuperJobSource(session, api_key=None).fetch(), [])
        session.get.assert_not_called()

    def test_expiring_token_is_refreshed_and_persisted(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "token.json"
            path.write_text('{"access_token":"old","refresh_token":"refresh","expires_in":1,"obtained_at":"2026-08-01T00:00:00+00:00"}')
            response = Mock(status_code=200)
            response.raise_for_status.return_value = None
            response.json.return_value = {"access_token": "new", "refresh_token": "next", "expires_in": 1209600}
            session = Mock(); session.post.return_value = response
            store = TokenStore(path, "client", "secret", session=session)
            self.assertEqual(store.get_access_token(), "new")
            self.assertEqual(__import__("json").loads(path.read_text())["access_token"], "new")
            session.post.assert_called_once()


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Verify RED**

Run: `venv/bin/python -m unittest tests.test_authenticated_sources -v`

Expected: missing `HHSource`, `SuperJobSource`, or `SourceBlocked`.

- [ ] **Step 3: Implement HH and SuperJob adapters**

`HHSource.fetch()` sends one request to `https://api.hh.ru/vacancies` with `text=React`, repeated `area=1&area=2`, `period=1`, `order_by=publication_time`, `per_page=50`, and `Authorization: Bearer ...`. On 403 it parses `request_id` and raises `SourceBlocked("HeadHunter blocked request; request_id=...")` without another request. Other non-200 statuses use `raise_for_status()`.

`SuperJobSource.fetch()` returns `[]` immediately when its key is missing. With a key, it requests `https://api.superjob.ru/2.0/vacancies/` once with `keyword=React`, `period=1`, `count=50`, and `X-Api-App-Id`; normalize `objects` into `Vacancy` records.

- [ ] **Step 4: Implement token storage and refresh without hardcoded secrets**

`hh_auth.py` must define `TokenStore(path: Path, client_id: str | None, client_secret: str | None, session)`:

- load `access_token`, `refresh_token`, `expires_in`, and `obtained_at` from JSON;
- fall back to token-file mtime when legacy JSON lacks `obtained_at`;
- refresh one day before expiry using `POST https://api.hh.ru/token` with `grant_type=refresh_token`;
- atomically replace the token file using a sibling temporary file;
- never log token or secret values.

`get_token.py` must read `HH_CLIENT_ID`, `HH_CLIENT_SECRET`, `HH_REDIRECT_URI`, and a one-time `--code` argument, exchange the code, add `obtained_at`, save via `TokenStore`, and never contain literal credentials or authorization codes.

- [ ] **Step 5: Verify GREEN**

Run: `venv/bin/python -m unittest tests.test_authenticated_sources -v`

Expected: 4 tests pass.

- [ ] **Step 6: Checkpoint**

Run: `rg -n "CLIENT_SECRET\s*=\s*[\"']|CODE\s*=\s*[\"']|Bearer [A-Za-z0-9]" --glob '*.py' .`

Expected: no hardcoded secret, code, or bearer token matches.

---

### Task 4: Aggregation, Cross-Source Deduplication, and Persistent History

**Files:**
- Create: `jobbot/storage.py`
- Create: `jobbot/service.py`
- Create: `tests/test_storage.py`
- Create: `tests/test_service.py`

**Interfaces:**
- Consumes: `Vacancy`, `matches_target`, and any object implementing `fetch() -> list[Vacancy]`.
- Produces: `SentStore.was_sent(vacancy)`, `SentStore.record(vacancy, sent_at)`, `SentStore.cleanup(now)`, `SentStore.source_count(source)`, `VacancyAggregator.fetch_candidates()`, and `PublicationService.run(dry_run=False)`.

- [ ] **Step 1: Write failing storage tests**

```python
# tests/test_storage.py
import json, unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from jobbot.storage import SentStore
from tests.test_models import vacancy


class SentStoreTests(unittest.TestCase):
    def test_record_survives_reload_and_matches_fingerprint(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sent.json"
            first = vacancy(source="habr", external_id="1")
            SentStore(path).record(first, datetime(2026, 8, 3, tzinfo=timezone.utc))
            duplicate = vacancy(source="hh", external_id="99")
            self.assertTrue(SentStore(path).was_sent(duplicate))

    def test_legacy_date_mapping_is_migrated(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sent.json"
            path.write_text(json.dumps({"2026-08-02": ["77"]}), encoding="utf-8")
            self.assertTrue(SentStore(path).was_sent(vacancy(source="hh", external_id="77")))

    def test_cleanup_removes_records_older_than_ninety_days(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sent.json"
            store = SentStore(path)
            store.record(vacancy(), datetime(2026, 4, 1, tzinfo=timezone.utc))
            store.cleanup(datetime(2026, 8, 3, tzinfo=timezone.utc))
            self.assertFalse(store.was_sent(vacancy()))

    def test_corrupt_json_is_backed_up(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sent.json"
            path.write_text("{broken", encoding="utf-8")
            SentStore(path)
            self.assertEqual(len(list(Path(tmp).glob("sent.json.corrupt-*"))), 1)


if __name__ == "__main__": unittest.main()
```

- [ ] **Step 2: Verify storage RED**

Run: `venv/bin/python -m unittest tests.test_storage -v`

Expected: import failure for missing `jobbot.storage`.

- [ ] **Step 3: Implement versioned atomic storage**

Use schema `{"version": 2, "records": [{"source_key": ..., "external_id": ..., "fingerprint": ..., "source": ..., "sent_at": ...}]}`. `was_sent()` matches exact `source_key`, `fingerprint`, or a migrated `legacy:<external_id>`. `cleanup()` drops records older than 90 days. `source_count(source)` returns the number of retained records from that source. `_save()` writes UTF-8 JSON to `<name>.tmp` and replaces the destination with `Path.replace()`.

On invalid JSON, move the original to `<name>.corrupt-YYYYmmddTHHMMSSZ`, initialize empty state, and log at critical level.

- [ ] **Step 4: Verify storage GREEN**

Run: `venv/bin/python -m unittest tests.test_storage -v`

Expected: 4 tests pass.

- [ ] **Step 5: Write failing aggregation/publication tests**

```python
# tests/test_service.py
import asyncio, unittest
from unittest.mock import AsyncMock, Mock

from jobbot.service import PublicationService, VacancyAggregator
from tests.test_models import vacancy


class ServiceTests(unittest.TestCase):
    def test_aggregator_keeps_working_sources_and_deduplicates(self):
        broken = Mock(); broken.fetch.side_effect = RuntimeError("down")
        one = Mock(); one.fetch.return_value = [vacancy(source="habr", external_id="1")]
        two = Mock(); two.fetch.return_value = [vacancy(source="hh", external_id="9")]
        candidates = VacancyAggregator([broken, one, two]).fetch_candidates()
        self.assertEqual(len(candidates), 1)

    def test_successful_send_records_exactly_one(self):
        aggregator = Mock(); aggregator.fetch_candidates.return_value = [vacancy(external_id="1"), vacancy(external_id="2")]
        store = Mock(); store.was_sent.return_value = False; store.source_count.return_value = 0
        bot = AsyncMock()
        result = asyncio.run(PublicationService(aggregator, store, bot, "@channel").run())
        self.assertEqual(result.status, "sent")
        bot.send_message.assert_awaited_once()
        store.record.assert_called_once()

    def test_failed_send_does_not_record(self):
        aggregator = Mock(); aggregator.fetch_candidates.return_value = [vacancy()]
        store = Mock(); store.was_sent.return_value = False; store.source_count.return_value = 0
        bot = AsyncMock(); bot.send_message.side_effect = RuntimeError("telegram down")
        with self.assertRaisesRegex(RuntimeError, "telegram down"):
            asyncio.run(PublicationService(aggregator, store, bot, "@channel").run())
        store.record.assert_not_called()

    def test_dry_run_neither_sends_nor_records(self):
        aggregator = Mock(); aggregator.fetch_candidates.return_value = [vacancy()]
        store = Mock(); store.was_sent.return_value = False; store.source_count.return_value = 0
        bot = AsyncMock()
        result = asyncio.run(PublicationService(aggregator, store, bot, "@channel").run(dry_run=True))
        self.assertEqual(result.status, "dry-run")
        bot.send_message.assert_not_awaited(); store.record.assert_not_called()


if __name__ == "__main__": unittest.main()
```

- [ ] **Step 6: Verify service RED**

Run: `venv/bin/python -m unittest tests.test_service -v`

Expected: import failure for missing `jobbot.service`.

- [ ] **Step 7: Implement aggregation and publication service**

`VacancyAggregator.fetch_candidates()` catches `Exception` around each source boundary, logs source name and exception, filters with `matches_target`, deduplicates by `source_key` and fingerprint, and sorts newest first.

`PublicationService.run()` excludes `store.was_sent(vacancy)`, chooses one candidate using `(store.source_count(vacancy.source), -vacancy.published_at.timestamp())` so less-used sources win before freshness, renders HTML, calls `bot.send_message(chat_id=..., text=..., parse_mode="HTML", disable_web_page_preview=False)`, and only then records it. Return `RunResult(status="sent"|"dry-run"|"empty", vacancy=Vacancy|None)`.

- [ ] **Step 8: Verify GREEN**

Run: `venv/bin/python -m unittest tests.test_storage tests.test_service -v`

Expected: 6 tests pass.

---

### Task 5: Validated Settings, Moscow Scheduler, and CLI Wiring

**Files:**
- Create: `jobbot/settings.py`
- Create: `jobbot/scheduler.py`
- Replace: `config.py`
- Replace: `bot.py`
- Create: `tests/test_settings.py`
- Create: `tests/test_scheduler.py`
- Create: `tests/test_cli.py`
- Modify: `requirements.txt`

**Interfaces:**
- Consumes: all source, store, and service interfaces from Tasks 1–4.
- Produces: `Settings.from_env(mapping)`, `register_jobs(scheduler, callback, times, timezone_name)`, `build_application(settings)`, and CLI flags `--run-once`, `--dry-run`.

- [ ] **Step 1: Write failing settings and scheduler tests**

```python
# tests/test_settings.py
import unittest
from jobbot.settings import Settings

class SettingsTests(unittest.TestCase):
    def test_missing_required_values_are_reported_together(self):
        with self.assertRaisesRegex(ValueError, "BOT_TOKEN.*CHANNEL_ID"):
            Settings.from_env({})

    def test_default_schedule_is_six_moscow_slots(self):
        settings = Settings.from_env({"BOT_TOKEN": "token", "CHANNEL_ID": "@jobs"})
        self.assertEqual(settings.timezone, "Europe/Moscow")
        self.assertEqual(settings.post_times, ("10:00", "12:00", "14:00", "16:00", "18:00", "20:00"))
```

```python
# tests/test_scheduler.py
import unittest
from unittest.mock import Mock
import schedule
from jobbot.scheduler import register_jobs

class SchedulerTests(unittest.TestCase):
    def test_registers_exactly_six_timezone_aware_daily_jobs(self):
        scheduler = schedule.Scheduler()
        callback = Mock()
        register_jobs(scheduler, callback, ("10:00", "12:00", "14:00", "16:00", "18:00", "20:00"), "Europe/Moscow")
        self.assertEqual(len(scheduler.jobs), 6)
        self.assertTrue(all(str(job.at_time_zone) == "Europe/Moscow" for job in scheduler.jobs))
        callback.assert_not_called()

if __name__ == "__main__": unittest.main()
```

- [ ] **Step 2: Verify RED**

Run: `venv/bin/python -m unittest tests.test_settings tests.test_scheduler -v`

Expected: missing settings/scheduler modules.

- [ ] **Step 3: Implement settings and scheduler**

`Settings` is a frozen dataclass containing tokens/keys, `Path("token.json")`, `Path("sent_vacancies.json")`, timezone, slots, and log level. `from_env()` validates `HH:MM` times with `datetime.strptime`, validates the timezone with `pytz.timezone`, and reports all missing required settings in one `ValueError`.

`register_jobs()` loops over `post_times` and calls `scheduler.every().day.at(time, timezone_name).do(callback)`. It does not invoke `callback` during registration.

- [ ] **Step 4: Verify settings/scheduler GREEN**

Run: `venv/bin/python -m unittest tests.test_settings tests.test_scheduler -v`

Expected: 3 tests pass.

- [ ] **Step 5: Write failing CLI wiring test**

```python
# tests/test_cli.py
import unittest
from unittest.mock import AsyncMock, patch
import bot

class CliTests(unittest.TestCase):
    def test_run_once_dry_run_executes_one_safe_cycle(self):
        service = AsyncMock()
        with patch.object(bot, "build_application", return_value=(service, None)), patch.object(bot, "load_settings"):
            exit_code = bot.main(["--run-once", "--dry-run"])
        self.assertEqual(exit_code, 0)
        service.run.assert_awaited_once_with(dry_run=True)

if __name__ == "__main__": unittest.main()
```

- [ ] **Step 6: Verify CLI RED**

Run: `venv/bin/python -m unittest tests.test_cli -v`

Expected: current `bot.main` does not accept argv or expose `build_application`.

- [ ] **Step 7: Replace bot entry point with explicit dependency wiring**

`build_application(settings)` creates one retry session, `TokenStore`, enabled source adapters, `VacancyAggregator`, `SentStore`, Telegram `Bot`, and `PublicationService`. `main(argv=None)` parses flags, validates settings before client construction, runs exactly once for `--run-once`, and otherwise registers jobs and enters a short `schedule.run_pending()` loop. The scheduled callback wraps `asyncio.run(service.run())`; startup only logs configured slots and does not run it.

Add `pytz==2025.2` to `requirements.txt`. Keep existing compatible dependencies pinned.

- [ ] **Step 8: Verify GREEN**

Run: `venv/bin/python -m unittest tests.test_cli tests.test_settings tests.test_scheduler -v`

Expected: 4 tests pass.

- [ ] **Step 9: Checkpoint**

Run: `venv/bin/python -m unittest discover -s tests -v`

Expected: every test from Tasks 1–5 passes with no network calls.

---

### Task 6: Secure Configuration, Documentation, and End-to-End Verification

**Files:**
- Modify: `.gitignore`
- Create: `.env.example`
- Modify: `.env` (remove the bare HH callback URL containing an authorization code; preserve existing Telegram values)
- Replace: `README.md`
- Remove after replacement is verified: `parser.py`, `database.py`, `test_hh.py`
- Verify: all project Python files and configuration files.

**Interfaces:**
- Consumes: CLI from Task 5.
- Produces: documented install, dry-run, production start, token refresh, and deployment workflow.

- [ ] **Step 1: Add a failing repository-safety test**

```python
# tests/test_repository_safety.py
import ast
import unittest
from pathlib import Path


class RepositorySafetyTests(unittest.TestCase):
    def test_sensitive_runtime_files_are_ignored(self):
        ignored = set(Path(".gitignore").read_text(encoding="utf-8").splitlines())
        self.assertTrue({".env", "token.json", "sent_vacancies.json"} <= ignored)

    def test_example_contains_names_without_real_token(self):
        example = Path(".env.example").read_text(encoding="utf-8")
        real_env = Path(".env").read_text(encoding="utf-8")
        token = next(line.split("=", 1)[1] for line in real_env.splitlines() if line.startswith("BOT_TOKEN="))
        self.assertIn("BOT_TOKEN=", example)
        self.assertNotIn(token, example)

    def test_token_helper_has_no_literal_secret_or_code(self):
        tree = ast.parse(Path("get_token.py").read_text(encoding="utf-8"))
        forbidden = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                names = [target.id for target in node.targets if isinstance(target, ast.Name)]
                forbidden.extend(name for name in names if name in {"CLIENT_SECRET", "CODE"} and node.value.value)
        self.assertEqual(forbidden, [])


if __name__ == "__main__": unittest.main()
```

- [ ] **Step 2: Verify RED**

Run: `venv/bin/python -m unittest tests.test_repository_safety -v`

Expected: failure because `token.json` is not yet ignored and `get_token.py` still has literal credentials.

- [ ] **Step 3: Secure local files and document operations**

`.env.example` must list:

```dotenv
BOT_TOKEN=
CHANNEL_ID=@your_channel
TIMEZONE=Europe/Moscow
POST_TIMES=10:00,12:00,14:00,16:00,18:00,20:00
HH_CLIENT_ID=
HH_CLIENT_SECRET=
HH_REDIRECT_URI=
SUPERJOB_API_KEY=
LOG_LEVEL=INFO
```

Update `.gitignore` for `.env`, `token.json`, `sent_vacancies.json`, `*.tmp`, and `*.corrupt-*`. Remove only the callback URL line from `.env`; do not alter the existing `BOT_TOKEN` or `CHANNEL_ID` values.

README must provide exact commands:

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp .env.example .env
venv/bin/python bot.py --run-once --dry-run
venv/bin/python bot.py
```

It must explain the six Moscow slots, source fallback behavior, optional SuperJob key, HH 403 behavior, BotFather/channel-admin requirements, and the difference between dry-run and live `--run-once`.

- [ ] **Step 4: Verify repository safety GREEN**

Run: `venv/bin/python -m unittest tests.test_repository_safety -v`

Expected: safety test passes.

- [ ] **Step 5: Remove superseded modules and verify imports**

Delete `parser.py`, `database.py`, and `test_hh.py` only after `rg -n "from (parser|database)|import (parser|database)" --glob '*.py' .` returns no active imports. Preserve `sent_vacancies.json` for automatic migration.

- [ ] **Step 6: Run the complete offline verification suite**

Run: `venv/bin/python -m unittest discover -s tests -v`

Expected: all tests pass, zero failures/errors, and no real network or Telegram calls.

- [ ] **Step 7: Run syntax and secret scans**

Run: `venv/bin/python -m compileall -q bot.py get_token.py hh_auth.py jobbot tests`

Expected: exit code 0.

Run: `rg -n "(BOT_TOKEN|CLIENT_SECRET|CODE)\s*=\s*[\"'][^\"']+[\"']|Bearer [A-Za-z0-9]" --glob '*.py' --glob '*.md' --glob '*.example' .`

Expected: no real secret literals. Documentation examples with empty values are acceptable.

- [ ] **Step 8: Perform read-only live dry-run**

Run: `venv/bin/python bot.py --run-once --dry-run`

Expected: at least one available source yields a selected React/Frontend vacancy; no Telegram send occurs and `sent_vacancies.json` is unchanged (verify checksum before and after).

- [ ] **Step 9: Validate Telegram identity without posting**

Run a short async `Bot(settings.bot_token).get_me()` diagnostic that prints only bot username.

Expected: Telegram returns the configured bot identity. Do not call `send_message` during verification.

- [ ] **Step 10: Final checkpoint**

Re-read `docs/superpowers/specs/2026-08-02-multisource-vacancy-bot-design.md` line by line and map every criterion to the Task 6 evidence. Report any external blocker such as all vacancy sources being unreachable; do not claim production readiness without the fresh outputs from Steps 6–9.
