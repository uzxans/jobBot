# Admin Configurable Vacancy Bot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let channel admins configure professions and city through Telegram commands, then use those settings for scheduled and manual vacancy posting.

**Architecture:** Store runtime search settings in a JSON file separate from secrets. Keep source adapters unchanged where possible, but pass dynamic search queries and city-aware target criteria into the publisher. Add Telegram command handlers for admin-only configuration, preview, immediate send, and status.

**Tech Stack:** Python 3.11, python-telegram-bot, requests, schedule, python-dotenv, unittest.

## Global Constraints

- Only Telegram users listed in `ADMIN_USER_IDS` can change settings or trigger manual channel sends.
- Runtime settings contain professions and city, not secrets.
- `--run-once` and `--dry-run` must keep working.
- Existing scheduled posting times stay `10:00`, `12:00`, `14:00`, `16:00`, `18:00`, `20:00`.
- A real Telegram send is recorded only after Telegram returns success.

---

### Task 1: Runtime Settings and Configurable Filtering

**Files:**
- Create: `jobbot/runtime_config.py`
- Modify: `jobbot/models.py`
- Modify: `jobbot/service.py`
- Modify: `jobbot/settings.py`
- Test: `tests/test_runtime_config.py`, `tests/test_models.py`, `tests/test_service.py`, `tests/test_settings.py`

**Interfaces:**
- Produces: `RuntimeConfig`, `RuntimeConfigStore`, `TargetCriteria`, `matches_target(vacancy, criteria=None)`.
- Consumes: `VacancyPublisher(..., criteria=TargetCriteria(...))`.

- [ ] Write failing tests for config persistence and trade-profession matching.
- [ ] Run targeted tests and confirm failures.
- [ ] Implement JSON runtime config, criteria-aware filtering, and settings values for `ADMIN_USER_IDS` and `RUNTIME_CONFIG_FILE`.
- [ ] Run targeted tests and full suite.

### Task 2: Admin Telegram Commands

**Files:**
- Create: `jobbot/commands.py`
- Modify: `bot.py`
- Test: `tests/test_commands.py`

**Interfaces:**
- Produces: command handlers for `/settings`, `/jobs`, `/preview`, `/send_now`, `/status`, `/reset_sent`.
- Consumes: `RuntimeConfigStore`, `VacancyPublisher`, `Settings.admin_user_ids`.

- [ ] Write failing tests for admin authorization and two-step `/jobs` flow.
- [ ] Run command tests and confirm failures.
- [ ] Implement command handlers and integrate polling with scheduled publication.
- [ ] Run command tests and full suite.

### Task 3: Documentation and Verification

**Files:**
- Modify: `README.md`
- Modify: `.env.example`

- [ ] Document admin IDs, settings file, commands, and manual verification commands.
- [ ] Run `venv/bin/python -m unittest -v`.
- [ ] Run `venv/bin/python bot.py --run-once --dry-run`.
