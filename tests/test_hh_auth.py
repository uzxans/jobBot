import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import get_token
from hh_auth import get_access_token


class HHAuthTests(unittest.TestCase):
    def test_get_access_token_reads_only_env_value(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text("HH_ACCESS_TOKEN=test-hh-token\n", encoding="utf-8")

            with patch("hh_auth.load_env_values", return_value={"HH_ACCESS_TOKEN": "test-hh-token"}):
                self.assertEqual(get_access_token(), "test-hh-token")

    def test_exchange_token_uses_only_hh_settings(self):
        fake_session = Mock()
        fake_response = Mock()
        fake_response.json.return_value = {"access_token": "abc"}
        fake_response.raise_for_status.return_value = None
        fake_session.post.return_value = fake_response

        with patch("get_token.load_env_values", return_value={
            "HH_CLIENT_ID": "client",
            "HH_CLIENT_SECRET": "secret",
            "HH_REDIRECT_URI": "https://example.test/callback",
        }), patch("get_token.build_http_session", return_value=fake_session):
            payload = get_token.exchange_token("code-123")

        self.assertEqual(payload["access_token"], "abc")
        self.assertEqual(fake_session.post.call_args.kwargs["data"]["client_id"], "client")


if __name__ == "__main__":
    unittest.main()
