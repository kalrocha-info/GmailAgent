from __future__ import annotations

from datetime import datetime, timedelta
import unittest

from googleapiclient.errors import HttpError

from gmail_agent.retention import (
    apply_inbox_retention,
    get_sao_paulo_tz,
    register_classified_messages,
)


class _Resp:
    def __init__(self, status: int) -> None:
        self.status = status
        self.reason = f"HTTP {status}"


class _FakeMessagesApi:
    def __init__(
        self,
        batch_errors: list[Exception] | None = None,
        single_errors: dict[str, Exception] | None = None,
    ) -> None:
        self.batch_calls: list[dict] = []
        self.modify_calls: list[dict] = []
        self._batch_errors = list(batch_errors or [])
        self._single_errors = dict(single_errors or {})

    def users(self):
        return self

    def messages(self):
        return self

    def batchModify(self, **kwargs):
        self.batch_calls.append(kwargs)
        error = self._batch_errors.pop(0) if self._batch_errors else None
        return _Executor(error)

    def modify(self, **kwargs):
        self.modify_calls.append(kwargs)
        error = self._single_errors.get(kwargs.get("id"))
        return _Executor(error)


class _Executor:
    def __init__(self, error: Exception | None = None) -> None:
        self._error = error

    def execute(self):
        if self._error is not None:
            raise self._error
        return {}


class InboxRetentionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tz = get_sao_paulo_tz()
        self.now = datetime(2026, 12, 25, 12, 0, tzinfo=self.tz)
        self.labels = [
            {"id": "INBOX", "name": "INBOX"},
            {"id": "UNREAD", "name": "UNREAD"},
            {"id": "news", "name": "06_NEWSLETTER"},
            {"id": "notif", "name": "04_NOTIFICACOES"},
            {"id": "urg", "name": "03_URGENTE"},
        ]

    def test_25h_message_archives_even_when_unread(self) -> None:
        gmail = _FakeMessagesApi()
        classified_at = (self.now - timedelta(hours=25)).isoformat()
        state = {"messages": {"m1": {"label": "06_NEWSLETTER", "classified_at": classified_at}}}
        report = {
            "labels": self.labels,
            "messages": [
                {"id": "m1", "subject": "Digest", "labelIds": ["INBOX", "UNREAD", "news"]},
            ],
        }

        result = apply_inbox_retention(gmail, report, state, retention_hours=24.0, now=self.now)

        self.assertEqual(result["summary"]["messages_archived"], 1)
        self.assertEqual(result["archived"][0]["subject"], "Digest")
        self.assertEqual(result["archived"][0]["label"], "06_NEWSLETTER")
        self.assertEqual(len(gmail.batch_calls), 1)
        self.assertEqual(gmail.batch_calls[0]["body"], {"ids": ["m1"], "removeLabelIds": ["INBOX"]})
        self.assertNotIn("m1", state["messages"])

    def test_23h_message_stays_in_inbox(self) -> None:
        gmail = _FakeMessagesApi()
        classified_at = (self.now - timedelta(hours=23)).isoformat()
        state = {"messages": {"m1": {"label": "04_NOTIFICACOES", "classified_at": classified_at}}}
        report = {
            "labels": self.labels,
            "messages": [
                {"id": "m1", "subject": "Recente", "labelIds": ["INBOX", "UNREAD", "notif"]},
            ],
        }

        result = apply_inbox_retention(gmail, report, state, retention_hours=24.0, now=self.now)

        self.assertEqual(result["summary"]["messages_archived"], 0)
        self.assertEqual(result["summary"]["messages_counting"], 1)
        self.assertEqual(gmail.batch_calls, [])
        self.assertEqual(state["messages"]["m1"]["classified_at"], classified_at)

    def test_clock_does_not_reset_on_rerun(self) -> None:
        gmail = _FakeMessagesApi()
        original = (self.now - timedelta(hours=10)).isoformat()
        state = {"messages": {"m1": {"label": "06_NEWSLETTER", "classified_at": original}}}

        register_classified_messages(
            state,
            [{"message_id": "m1", "applied_target_label": "06_NEWSLETTER", "archived_from_inbox": False}],
            now=self.now,
        )
        self.assertEqual(state["messages"]["m1"]["classified_at"], original)

        report = {
            "labels": self.labels,
            "messages": [{"id": "m1", "subject": "Digest", "labelIds": ["INBOX", "news"]}],
        }
        apply_inbox_retention(gmail, report, state, retention_hours=24.0, now=self.now + timedelta(hours=2))
        self.assertEqual(state["messages"]["m1"]["classified_at"], original)

    def test_old_untracked_message_starts_counting_without_archiving(self) -> None:
        gmail = _FakeMessagesApi()
        state = {"messages": {}}
        report = {
            "labels": self.labels,
            "messages": [{"id": "old1", "subject": "Antiga", "labelIds": ["INBOX", "news"]}],
        }

        result = apply_inbox_retention(gmail, report, state, retention_hours=24.0, now=self.now)

        self.assertEqual(result["summary"]["messages_archived"], 0)
        self.assertEqual(result["summary"]["messages_seeded"], 1)
        self.assertEqual(result["summary"]["messages_counting"], 1)
        self.assertEqual(gmail.batch_calls, [])
        self.assertEqual(state["messages"]["old1"]["classified_at"], self.now.isoformat())

    def test_exempt_label_never_archives(self) -> None:
        gmail = _FakeMessagesApi()
        classified_at = (self.now - timedelta(hours=72)).isoformat()
        state = {"messages": {"u1": {"label": "03_URGENTE", "classified_at": classified_at}}}
        report = {
            "labels": self.labels,
            "messages": [{"id": "u1", "subject": "Urgente", "labelIds": ["INBOX", "urg"]}],
        }

        result = apply_inbox_retention(
            gmail,
            report,
            state,
            retention_hours=24.0,
            exempt_labels=frozenset({"03_URGENTE"}),
            now=self.now,
        )

        self.assertEqual(result["summary"]["messages_archived"], 0)
        self.assertEqual(result["summary"]["messages_exempt"], 1)
        self.assertEqual(gmail.batch_calls, [])

    def test_retries_on_429_and_403_with_backoff(self) -> None:
        sleeps: list[float] = []
        gmail = _FakeMessagesApi(
            batch_errors=[
                HttpError(_Resp(429), b"rate limit"),
                HttpError(_Resp(403), b"quota exceeded"),
            ]
        )
        classified_at = (self.now - timedelta(hours=30)).isoformat()
        state = {"messages": {"m1": {"label": "06_NEWSLETTER", "classified_at": classified_at}}}
        report = {
            "labels": self.labels,
            "messages": [{"id": "m1", "subject": "Digest", "labelIds": ["INBOX", "news"]}],
        }

        result = apply_inbox_retention(
            gmail,
            report,
            state,
            retention_hours=24.0,
            now=self.now,
            sleep_fn=sleeps.append,
            base_delay=1.5,
        )

        self.assertEqual(result["summary"]["messages_archived"], 1)
        self.assertEqual(len(gmail.batch_calls), 3)
        self.assertEqual(sleeps, [1.5, 3.0])

    def test_cleans_already_archived_and_nonexistent_records(self) -> None:
        gmail = _FakeMessagesApi(
            batch_errors=[HttpError(_Resp(404), b"not found")],
            single_errors={"gone": HttpError(_Resp(404), b"not found")},
        )
        old = (self.now - timedelta(hours=30)).isoformat()
        state = {
            "messages": {
                "already_out": {"label": "06_NEWSLETTER", "classified_at": old},
                "gone": {"label": "06_NEWSLETTER", "classified_at": old},
                "valid": {"label": "06_NEWSLETTER", "classified_at": old},
            }
        }
        report = {
            "labels": self.labels,
            "messages": [
                {"id": "gone", "subject": "Apagada", "labelIds": ["INBOX", "news"]},
                {"id": "valid", "subject": "Valida", "labelIds": ["INBOX", "news"]},
            ],
        }

        result = apply_inbox_retention(
            gmail,
            report,
            state,
            retention_hours=24.0,
            now=self.now,
            authoritative_inbox=True,
        )

        self.assertEqual(result["summary"]["messages_archived"], 1)
        self.assertEqual(set(result["cleaned_ids"]), {"already_out", "gone"})
        self.assertEqual(state["messages"], {})


if __name__ == "__main__":
    unittest.main()
