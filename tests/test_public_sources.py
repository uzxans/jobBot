import unittest
from unittest.mock import Mock

from jobbot.sources import HHSource, HabrSource, SuperJobSource, TrudvsemSource


class PublicSourceTests(unittest.TestCase):
    def test_habr_normalizes_rss_item(self):
        response = Mock(
            status_code=200,
            text="""<?xml version='1.0'?>
            <rss><channel><item>
              <guid>https://career.habr.com/vacancies/100</guid>
              <title>React developer</title>
              <link>https://career.habr.com/vacancies/100</link>
              <description>Компания: Acme; Москва; Можно удалённо; TypeScript</description>
              <pubDate>Mon, 03 Aug 2026 07:00:00 +0000</pubDate>
            </item></channel></rss>""",
        )
        response.raise_for_status.return_value = None
        session = Mock()
        session.get.return_value = response

        items = HabrSource(session).fetch()

        self.assertEqual(items[0].source_key, "habr:100")
        self.assertTrue(items[0].remote)
        self.assertEqual(items[0].title, "React developer")

    def test_trudvsem_normalizes_api_item(self):
        response = Mock(status_code=200)
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "results": {
                "vacancies": [
                    {
                        "vacancy": {
                            "id": "abc",
                            "job-name": "Frontend React разработчик",
                            "company": {
                                "name": "ООО Пример",
                                "phone": "+7 812 000-00-00",
                                "email": "company@example.test",
                            },
                            "region": {"name": "Город Москва"},
                            "salary": "от 180000",
                            "requirement": {
                                "experience": "2 года",
                                "qualification": "TypeScript",
                            },
                            "vac_url": "https://trudvsem.ru/vacancy/abc",
                            "creation-date": "2026-08-03T10:00:00+0300",
                            "employment": "Удаленная",
                            "contact-person": "Иван Иванов",
                            "contact_list": [
                                {
                                    "contact_type": "Телефон",
                                    "contact_value": "+7 812 123-45-67",
                                },
                                {
                                    "contact_type": "Эл. почта",
                                    "contact_value": "hr@example.test",
                                },
                            ],
                        }
                    }
                ]
            }
        }
        session = Mock()
        session.get.return_value = response

        items = TrudvsemSource(session, region_codes=("7700000000000",)).fetch()

        self.assertEqual(items[0].source_key, "trudvsem:abc")
        self.assertEqual(items[0].company, "ООО Пример")
        self.assertTrue(items[0].remote)
        self.assertEqual(items[0].phone, "+7 812 123-45-67")
        self.assertEqual(items[0].email, "hr@example.test")
        self.assertEqual(items[0].contact_person, "Иван Иванов")

    def test_trudvsem_reads_contacts_from_company_and_camel_case_fields(self):
        response = Mock(status_code=200)
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "results": {
                "vacancies": [
                    {
                        "vacancy": {
                            "id": "def",
                            "job-name": "Слесарь-сантехник",
                            "company": {
                                "name": "ООО Дом",
                                "phone": "+7 999 111-22-33",
                                "email": "company@example.test",
                            },
                            "region": {"name": "Город Санкт-Петербург"},
                            "requirement": {"qualification": "Ремонт"},
                            "vac_url": "https://trudvsem.ru/vacancy/card/def",
                            "creation-date": "2026-08-04T10:00:00+0300",
                            "contactPerson": "Пётр Петров",
                        }
                    }
                ]
            }
        }
        session = Mock()
        session.get.return_value = response

        items = TrudvsemSource(session, region_codes=("7800000000000",)).fetch()

        self.assertEqual(items[0].phone, "+7 999 111-22-33")
        self.assertEqual(items[0].email, "company@example.test")
        self.assertEqual(items[0].contact_person, "Пётр Петров")

    def test_trudvsem_skips_malformed_item(self):
        response = Mock(status_code=200)
        response.raise_for_status.return_value = None
        response.json.return_value = {"results": {"vacancies": [{"vacancy": {"id": ""}}]}}
        session = Mock()
        session.get.return_value = response

        items = TrudvsemSource(session, region_codes=("7700000000000",)).fetch()

        self.assertEqual(items, [])

    def test_hh_queries_moscow_and_spb_and_skips_403(self):
        forbidden = Mock(status_code=403, text='{"errors":[{"type":"forbidden"}]}')
        allowed = Mock(status_code=200)
        allowed.raise_for_status.return_value = None
        allowed.json.return_value = {
            "items": [
                {
                    "id": "77",
                    "name": "React dev",
                    "employer": {"name": "Acme"},
                    "area": {"name": "Санкт-Петербург"},
                    "schedule": {"id": "remote"},
                    "salary": None,
                    "experience": {"name": "Middle"},
                    "alternate_url": "https://hh.ru/vacancy/77",
                    "published_at": "2026-08-03T07:00:00+0000",
                }
            ]
        }
        session = Mock()
        session.get.side_effect = [forbidden, allowed]

        items = HHSource(session, queries=("react",), area_ids=(1, 2), access_token="token").fetch()

        self.assertEqual([call.kwargs["params"]["area"] for call in session.get.call_args_list], [1, 2])
        self.assertEqual(items[0].source_key, "hh:77")

    def test_superjob_queries_multiple_towns(self):
        response = Mock(status_code=200)
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "objects": [
                {
                    "id": 501,
                    "profession": "React developer",
                    "firm_name": "Acme",
                    "town": {"title": "Москва"},
                    "work_format": "Удаленная работа",
                    "payment_from": 200000,
                    "payment_to": 0,
                    "currency": "rub",
                    "experience": {"title": "1-3 года"},
                    "candidat": "TypeScript",
                    "link": "https://superjob.ru/vacancy/501",
                    "date_published": 1785740400,
                }
            ]
        }
        session = Mock()
        session.get.side_effect = [response, response]

        items = SuperJobSource(session, queries=("react",), api_key="key", town_ids=(4, 14)).fetch()

        self.assertEqual([call.kwargs["params"]["town"] for call in session.get.call_args_list], [4, 14])
        self.assertEqual(items[0].source_key, "superjob:501")


if __name__ == "__main__":
    unittest.main()
