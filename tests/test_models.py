import unittest
from datetime import datetime, timezone

from jobbot.models import TargetCriteria, Vacancy, matches_target, render_vacancy_html


def make_vacancy(**overrides):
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
        first = make_vacancy(source="habr", external_id="1")
        second = make_vacancy(
            source="hh",
            external_id="99",
            title=" react  frontend developer ",
            company="A&B",
        )
        self.assertEqual(first.fingerprint, second.fingerprint)

    def test_filter_accepts_target_city_and_react(self):
        self.assertTrue(matches_target(make_vacancy()))

    def test_filter_accepts_remote_frontend_typescript(self):
        vacancy = make_vacancy(
            title="Frontend developer",
            description="TypeScript",
            location="",
            remote=True,
        )
        self.assertTrue(matches_target(vacancy))

    def test_filter_rejects_unrelated_role(self):
        self.assertFalse(matches_target(make_vacancy(title="Бухгалтер", description="1С")))

    def test_filter_rejects_non_target_location(self):
        self.assertFalse(matches_target(make_vacancy(location="Казань", remote=False)))

    def test_filter_accepts_configured_trade_profession_and_city(self):
        criteria = TargetCriteria(professions=("Сварщик", "Грузчик"), city="Санкт-Петербург")
        vacancy = make_vacancy(
            title="Сварщик на производство",
            description="Полная занятость",
            location="Санкт-Петербург",
        )
        self.assertTrue(matches_target(vacancy, criteria))

    def test_filter_rejects_configured_profession_in_wrong_city(self):
        criteria = TargetCriteria(professions=("Сварщик", "Грузчик"), city="Санкт-Петербург")
        vacancy = make_vacancy(
            title="Сварщик",
            description="Работа на складе",
            location="Казань",
            remote=False,
        )
        self.assertFalse(matches_target(vacancy, criteria))

    def test_renderer_escapes_untrusted_fields_and_url(self):
        message = render_vacancy_html(make_vacancy())
        self.assertIn("A &amp; B", message)
        self.assertIn("React &lt;TypeScript&gt;", message)
        self.assertIn("a=1&amp;b=2", message)
        self.assertIn("Источник: Хабр Карьера", message)

    def test_renderer_includes_contacts_when_available(self):
        message = render_vacancy_html(
            make_vacancy(
                phone="+7 999 111-22-33",
                email="hr@example.test",
                contact_person="Иван & Пётр",
            )
        )

        self.assertIn("☎️ +7 999 111-22-33", message)
        self.assertIn("✉️ hr@example.test", message)
        self.assertIn("Контакт: Иван &amp; Пётр", message)


if __name__ == "__main__":
    unittest.main()
