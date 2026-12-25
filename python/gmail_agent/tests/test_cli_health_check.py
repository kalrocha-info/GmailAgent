from __future__ import annotations

import unittest
from unittest.mock import patch

from gmail_agent import cli, commands


class _FakeProfileService:
    def __init__(self, should_fail: bool = False) -> None:
        self._should_fail = should_fail

    def users(self):
        return self

    def getProfile(self, userId: str = "me"):
        return self

    def execute(self):
        if self._should_fail:
            raise RuntimeError("token invalido")
        return {"emailAddress": "teste@example.com", "messagesTotal": 42}


class HealthCheckExitCodeTests(unittest.TestCase):
    def test_health_check_returns_exit_code_0_on_success(self) -> None:
        with patch.object(commands, "build_all_services", return_value=(_FakeProfileService(), None)):
            with patch("sys.argv", ["gmail-agent", "health-check"]):
                exit_code = cli.main()
        self.assertEqual(exit_code, 0)

    def test_health_check_returns_exit_code_1_on_failure(self) -> None:
        with patch.object(commands, "build_all_services", side_effect=RuntimeError("OAUTH_REAUTH_REQUIRED")):
            with patch("sys.argv", ["gmail-agent", "health-check"]):
                exit_code = cli.main()
        self.assertEqual(exit_code, 1)


if __name__ == "__main__":
    unittest.main()
