from __future__ import annotations

from datetime import datetime

from jobbot.http import build_http_session
from jobbot.sources import HHSource
from hh_auth import get_access_token


class HHParser:
    def __init__(self):
        self.session = build_http_session()
        self.source = HHSource(
            self.session,
            queries=("React developer", "Frontend React", "React разработчик"),
            area_ids=(1, 2),
            access_token=get_access_token(),
        )

    def get_new_vacancies(self, last_check_time):
        result = []
        for vacancy in self.source.fetch():
            if vacancy.published_at > last_check_time:
                result.append(
                    {
                        "id": vacancy.source_key,
                        "title": vacancy.title,
                        "company": vacancy.company,
                        "city": vacancy.location,
                        "salary": vacancy.salary,
                        "experience": vacancy.experience,
                        "description": vacancy.description,
                        "url": vacancy.url,
                        "published_at": vacancy.published_at,
                    }
                )
        return result

    def get_vacancies_by_keyword(self, keyword, limit=5):
        source = HHSource(self.session, queries=(keyword,), area_ids=(1, 2), access_token=get_access_token())
        result = []
        for vacancy in source.fetch()[:limit]:
            result.append({"title": vacancy.title, "url": vacancy.url})
        return result
