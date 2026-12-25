from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from gmail_agent import commands
from gmail_agent.config import AppConfig
from gmail_agent.housekeeping import apply_reports_retention, rotate_log_file
from gmail_agent.retention import apply_inbox_retention, get_sao_paulo_tz


class HousekeepingTests(unittest.TestCase):
    def test_rotate_log_dry_run_does_not_modify_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "maintain-recent.log"
            log_path.write_bytes(b"x" * (2 * 1024 * 1024))

            result = rotate_log_file(log_path, max_mb=1.0, keep_backups=2, dry_run=True)

            self.assertTrue(result["needs_rotation"])
            self.assertFalse(result["rotated"])
            self.assertEqual(log_path.stat().st_size, 2 * 1024 * 1024)

    def test_rotate_log_creates_backup_and_prunes_oldest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_dir = Path(tmp)
            log_path = log_dir / "maintain-recent.log"
            b1 = log_dir / "maintain-recent.log.20260101-000001"
            b2 = log_dir / "maintain-recent.log.20260102-000001"
            b1.write_text("old1", encoding="utf-8")
            b2.write_text("old2", encoding="utf-8")
            os.utime(b1, (1000, 1000))
            os.utime(b2, (2000, 2000))
            log_path.write_bytes(b"y" * (2 * 1024 * 1024))

            result = rotate_log_file(log_path, max_mb=1.0, keep_backups=2, dry_run=False)

            self.assertTrue(result["rotated"])
            self.assertEqual(log_path.stat().st_size, 0)
            self.assertTrue(Path(result["backup_created"]).exists())
            self.assertFalse(b1.exists())
            self.assertTrue(b2.exists())

    def test_reports_retention_dry_run_and_apply(self) -> None:
        now = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir = Path(tmp)
            old_file = reports_dir / "maintain-recent-old.json"
            mid_file = reports_dir / "maintain-recent-mid.json"
            new_file = reports_dir / "maintain-recent-new.json"
            old_file.write_text("old", encoding="utf-8")
            mid_file.write_text("mid", encoding="utf-8")
            new_file.write_text("new", encoding="utf-8")

            old_ts = (now - timedelta(days=40)).timestamp()
            mid_ts = (now - timedelta(days=2)).timestamp()
            new_ts = (now - timedelta(days=1)).timestamp()
            os.utime(old_file, (old_ts, old_ts))
            os.utime(mid_file, (mid_ts, mid_ts))
            os.utime(new_file, (new_ts, new_ts))

            sim = apply_reports_retention(
                reports_dir,
                retention_days=30,
                max_files=1,
                now=now,
                dry_run=True,
            )
            self.assertEqual(sim["keep_count"], 1)
            self.assertEqual(sim["delete_count"], 2)
            self.assertTrue(old_file.exists())
            self.assertTrue(mid_file.exists())

            real = apply_reports_retention(
                reports_dir,
                retention_days=30,
                max_files=1,
                now=now,
                dry_run=False,
            )
            self.assertEqual(real["deleted_count"], 2)
            self.assertFalse(old_file.exists())
            self.assertFalse(mid_file.exists())
            self.assertTrue(new_file.exists())


class MaintainRecentDryRunAndReuseTests(unittest.TestCase):
    def test_retention_dry_run_does_not_call_batch_modify(self) -> None:
        tz = get_sao_paulo_tz()
        now = datetime(2026, 12, 25, 12, 0, tzinfo=tz)

        class _FailIfCalledGmail:
            def users(self):
                raise AssertionError("Gmail API nao deveria ser chamada em dry-run")

        state = {
            "messages": {
                "m1": {
                    "label": "06_NEWSLETTER",
                    "classified_at": (now - timedelta(hours=30)).isoformat(),
                }
            }
        }
        report = {
            "labels": [{"id": "INBOX", "name": "INBOX"}, {"id": "news", "name": "06_NEWSLETTER"}],
            "messages": [{"id": "m1", "subject": "Digest", "labelIds": ["INBOX", "news"]}],
        }

        result = apply_inbox_retention(_FailIfCalledGmail(), report, state, now=now, dry_run=True)

        self.assertEqual(result["summary"]["messages_archived"], 1)
        self.assertTrue(result["archived"][0]["dry_run"])
        self.assertIn("m1", state["messages"])

    def test_maintain_recent_dry_run_fetches_labels_and_filters_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = AppConfig(
                project_root=root,
                credentials_file=root / "credentials.json",
                token_file=root / "token.json",
                reports_dir=root / "reports",
                state_dir=root / "state",
                learning_rules_file=root / "state" / "learned-rules.json",
                inbox_retention_file=root / "state" / "inbox-retention.json",
            )
            labels = [
                {"id": "INBOX", "name": "INBOX", "type": "system"},
                {"id": "urg", "name": "03_URGENTE", "type": "user"},
                {"id": "notif", "name": "04_NOTIFICACOES", "type": "user"},
            ]
            msg = {
                "id": "m1",
                "threadId": "t1",
                "from": "Google <no-reply@accounts.google.com>",
                "subject": "Alerta de segurança",
                "snippet": "Novo login detectado",
                "labelIds": ["INBOX", "notif"],
            }
            fake_report = {
                "summary": {"messages_sampled": 1, "labels_total": 3, "filters_total": 0, "contacts_total": 0},
                "labels": labels,
                "filters": [],
                "contacts": [],
                "messages": [msg],
            }

            class _NoWriteGmail:
                def users(self):
                    raise AssertionError("Gmail modify/labels nao deve ser chamado em dry-run")

            with (
                patch.object(commands, "load_config", return_value=cfg),
                patch.object(commands, "build_gmail_service", return_value=_NoWriteGmail()),
                patch.object(commands, "fetch_labels", return_value=labels) as m_labels,
                patch.object(commands, "fetch_filters", return_value=[]) as m_filters,
                patch.object(commands, "analyze_workspace", return_value=fake_report) as m_analyze,
            ):
                output = commands.run_maintain_recent(limit=50, recent_days=7, learning_days=14, dry_run=True)

            self.assertEqual(m_labels.call_count, 1)
            self.assertEqual(m_filters.call_count, 1)
            self.assertEqual(m_analyze.call_count, 2)
            self.assertIn("maintain-recent-dry-run-", output)
            self.assertFalse(cfg.learning_rules_file.exists())
            self.assertFalse(cfg.inbox_retention_file.exists())


if __name__ == "__main__":
    unittest.main()
