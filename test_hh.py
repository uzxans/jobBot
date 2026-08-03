import unittest

from parser import HHParser
from hh_auth import get_access_token


class HHParserImportTests(unittest.TestCase):
    def test_parser_has_search_methods(self):
        parser = HHParser()
        self.assertTrue(hasattr(parser, "get_new_vacancies"))
        self.assertTrue(hasattr(parser, "get_vacancies_by_keyword"))

    def test_hh_auth_returns_string(self):
        self.assertIsInstance(get_access_token(), str)


if __name__ == "__main__":
    unittest.main()
