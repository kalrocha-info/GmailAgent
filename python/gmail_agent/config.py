from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppConfig:
    project_root: Path
    credentials_file: Path
    token_file: Path
    reports_dir: Path
    state_dir: Path
    learning_rules_file: Path
    inbox_retention_file: Path
    inbox_retention_hours: float = 24.0
    inbox_exempt_labels: frozenset[str] = frozenset()
    log_max_mb: float = 10.0
    log_keep_backups: int = 5
    reports_retention_days: int = 30
    reports_max_files: int = 200
    gmail_page_size: int = 100
    contact_page_size: int = 200


SCOPES = [
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.settings.basic",
    "https://www.googleapis.com/auth/contacts.readonly",
]


def load_config() -> AppConfig:
    project_root = Path(__file__).resolve().parents[2]
    return AppConfig(
        project_root=project_root,
        credentials_file=project_root / "credentials.json",
        token_file=project_root / "token.json",
        reports_dir=project_root / "reports",
        state_dir=project_root / "state",
        learning_rules_file=project_root / "state" / "learned-rules.json",
        inbox_retention_file=project_root / "state" / "inbox-retention.json",
        inbox_retention_hours=24.0,
        inbox_exempt_labels=frozenset(),
        log_max_mb=10.0,
        log_keep_backups=5,
        reports_retention_days=30,
        reports_max_files=200,
    )
