from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Iterable

from jobbot.models import TargetCriteria, Vacancy, matches_target, render_vacancy_html


logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class PublishResult:
    status: str
    vacancy: Vacancy | None
    examined: int


class VacancyPublisher:
    def __init__(self, sources, store, telegram_client, channel_id: str, criteria: TargetCriteria | None = None) -> None:
        self.sources = list(sources)
        self.store = store
        self.telegram_client = telegram_client
        self.channel_id = channel_id
        self.criteria = criteria

    def _gather_candidates(self) -> list[Vacancy]:
        candidates: list[Vacancy] = []
        for source in self.sources:
            try:
                candidates.extend(source.fetch())
            except Exception as exc:
                logger.warning("Source failed: %s", exc)
        deduped: dict[str, Vacancy] = {}
        for vacancy in sorted(candidates, key=lambda item: item.published_at, reverse=True):
            if not matches_target(vacancy, self.criteria):
                continue
            if self.store.was_sent(vacancy.source_key, vacancy.fingerprint):
                continue
            deduped.setdefault(vacancy.fingerprint, vacancy)
        return list(deduped.values())

    async def publish_once(self, dry_run: bool = False) -> PublishResult:
        self.store.cleanup()
        candidates = self._gather_candidates()
        if not candidates:
            return PublishResult(status="no_vacancies", vacancy=None, examined=0)

        chosen = candidates[0]
        if dry_run:
            return PublishResult(status="dry_run", vacancy=chosen, examined=len(candidates))

        try:
            await self.telegram_client.send_message(
                chat_id=self.channel_id,
                text=render_vacancy_html(chosen),
                parse_mode="HTML",
                disable_web_page_preview=False,
            )
        except Exception:
            logger.exception("Telegram send failed")
            return PublishResult(status="send_failed", vacancy=chosen, examined=len(candidates))

        self.store.mark_sent(chosen.source_key, chosen.fingerprint, chosen.source)
        return PublishResult(status="sent", vacancy=chosen, examined=len(candidates))
