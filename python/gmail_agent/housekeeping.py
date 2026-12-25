from __future__ import annotations

import logging
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def plan_log_rotation(
    log_path: Path,
    max_mb: float = 10.0,
    keep_backups: int = 5,
) -> dict[str, Any]:
    """Avalia se `log_path` ultrapassa `max_mb` e quais backups antigos sairiam."""
    max_bytes = int(max_mb * 1024 * 1024)
    exists = log_path.exists()
    size_bytes = log_path.stat().st_size if exists else 0
    needs_rotation = exists and size_bytes > max_bytes

    backup_pattern = f"{log_path.name}.*"
    existing_backups = sorted(
        (p for p in log_path.parent.glob(backup_pattern) if p.is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    ) if log_path.parent.exists() else []

    backups_to_delete: list[dict[str, Any]] = []
    if needs_rotation and keep_backups >= 0:
        # Após rotacionar, o log atual ocupa a vaga .1, então mantemos (keep_backups - 1) backups anteriores.
        max_existing_to_keep = max(0, keep_backups - 1)
        for path in existing_backups[max_existing_to_keep:]:
            backups_to_delete.append({
                "path": str(path),
                "size_bytes": path.stat().st_size,
            })

    return {
        "log_path": str(log_path),
        "exists": exists,
        "size_bytes": size_bytes,
        "size_mb": round(size_bytes / (1024 * 1024), 2),
        "max_mb": max_mb,
        "keep_backups": keep_backups,
        "needs_rotation": needs_rotation,
        "existing_backups": len(existing_backups),
        "backups_to_delete": backups_to_delete,
    }


def rotate_log_file(
    log_path: Path,
    max_mb: float = 10.0,
    keep_backups: int = 5,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Rotaciona `log_path` quando exceder `max_mb`, preservando até `keep_backups` cópias."""
    plan = plan_log_rotation(log_path, max_mb=max_mb, keep_backups=keep_backups)
    plan["dry_run"] = dry_run
    plan["rotated"] = False
    plan["backup_created"] = None
    plan["deleted_backups"] = []

    if not plan["needs_rotation"] or dry_run:
        return plan

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    backup_path = log_path.with_name(f"{log_path.name}.{stamp}")
    counter = 1
    while backup_path.exists():
        backup_path = log_path.with_name(f"{log_path.name}.{stamp}-{counter}")
        counter += 1

    shutil.move(str(log_path), str(backup_path))
    log_path.write_text("", encoding="utf-8")
    plan["rotated"] = True
    plan["backup_created"] = str(backup_path)

    for item in plan["backups_to_delete"]:
        target = Path(item["path"])
        if target.exists():
            target.unlink()
            plan["deleted_backups"].append(item["path"])

    logger.info(
        "Log rotacionado: %s -> %s (%.2f MB); backups removidos: %d",
        log_path, backup_path, plan["size_mb"], len(plan["deleted_backups"]),
    )
    return plan


def plan_reports_retention(
    reports_dir: Path,
    retention_days: int = 30,
    max_files: int = 200,
    now: datetime | None = None,
) -> dict[str, Any]:
    """
    Calcula quais ficheiros em `reports_dir` seriam removidos pelas regras de
    idade (`retention_days`) e limite total (`max_files`).
    """
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    cutoff_ts = (current - timedelta(days=retention_days)).timestamp()

    if not reports_dir.exists():
        return {
            "reports_dir": str(reports_dir),
            "retention_days": retention_days,
            "max_files": max_files,
            "total_files": 0,
            "total_bytes": 0,
            "total_mb": 0.0,
            "keep_count": 0,
            "delete_count": 0,
            "delete_bytes": 0,
            "delete_mb": 0.0,
            "to_delete": [],
        }

    files = sorted(
        (p for p in reports_dir.iterdir() if p.is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    total_bytes = sum(p.stat().st_size for p in files)

    to_delete_paths: list[tuple[Path, str, int]] = []
    kept = 0
    for idx, path in enumerate(files):
        stat = path.stat()
        reasons = []
        if stat.st_mtime < cutoff_ts:
            reasons.append(f"mais antigo que {retention_days} dias")
        if max_files >= 0 and idx >= max_files:
            reasons.append(f"acima do limite de {max_files} ficheiros")
        if reasons:
            to_delete_paths.append((path, "; ".join(reasons), stat.st_size))
        else:
            kept += 1

    delete_bytes = sum(size for _, _, size in to_delete_paths)
    return {
        "reports_dir": str(reports_dir),
        "retention_days": retention_days,
        "max_files": max_files,
        "total_files": len(files),
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024 * 1024), 2),
        "keep_count": kept,
        "delete_count": len(to_delete_paths),
        "delete_bytes": delete_bytes,
        "delete_mb": round(delete_bytes / (1024 * 1024), 2),
        "to_delete": [
            {"path": str(path), "size_bytes": size, "reason": reason}
            for path, reason, size in to_delete_paths
        ],
    }


def apply_reports_retention(
    reports_dir: Path,
    retention_days: int = 30,
    max_files: int = 200,
    now: datetime | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Aplica retenção em `reports_dir`. Com `dry_run=True`, nada é apagado."""
    plan = plan_reports_retention(
        reports_dir=reports_dir,
        retention_days=retention_days,
        max_files=max_files,
        now=now,
    )
    plan["dry_run"] = dry_run
    deleted: list[str] = []
    failed: list[dict[str, str]] = []

    if not dry_run:
        for item in plan["to_delete"]:
            path = Path(item["path"])
            try:
                if path.exists():
                    path.unlink()
                    deleted.append(item["path"])
            except OSError as exc:
                failed.append({"path": item["path"], "error": str(exc)})

    plan["deleted_count"] = len(deleted)
    plan["failed"] = failed
    return plan
