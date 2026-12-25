from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from googleapiclient.errors import HttpError

from .migration import ARCHIVE_TARGET_LABELS, TARGET_LABELS, is_classification_label

logger = logging.getLogger(__name__)

_RETRYABLE_STATUS_CODES = {403, 429, 500, 502, 503, 504}


def get_sao_paulo_tz():
    try:
        return ZoneInfo("America/Sao_Paulo")
    except ZoneInfoNotFoundError:
        # Brasil aboliu o horário de verão em 2019; America/Sao_Paulo é UTC-3.
        return timezone(timedelta(hours=-3), name="America/Sao_Paulo")


def _now_sp(now: datetime | None = None) -> datetime:
    tz = get_sao_paulo_tz()
    if now is None:
        return datetime.now(tz)
    if now.tzinfo is None:
        return now.replace(tzinfo=tz)
    return now.astimezone(tz)


def _parse_iso_sp(value: str | None) -> datetime | None:
    if not value:
        return None
    tz = get_sao_paulo_tz()
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=tz)
    return parsed.astimezone(tz)


def empty_retention_state() -> dict[str, Any]:
    return {"messages": {}}


def load_retention_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return empty_retention_state()
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("messages"), dict):
        return empty_retention_state()
    return data


def save_retention_state(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(f"{path.suffix}.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_path, path)


def register_classified_messages(
    state: dict[str, Any],
    changed_messages: list[dict[str, Any]],
    now: datetime | None = None,
) -> int:
    """
    Regista a data/hora de classificação das mensagens que permanecem na inbox.
    Reexecuções nunca reiniciam o relógio de uma mensagem já registada.
    """
    now_iso = _now_sp(now).isoformat()
    records = state.setdefault("messages", {})
    added = 0
    for item in changed_messages:
        msg_id = item.get("message_id")
        target = item.get("applied_target_label")
        if not msg_id or not target:
            continue
        if item.get("archived_from_inbox") or target in ARCHIVE_TARGET_LABELS:
            records.pop(msg_id, None)
            continue
        if msg_id in records:
            continue
        records[msg_id] = {
            "label": target,
            "classified_at": now_iso,
        }
        added += 1
    return added


def _pick_primary_label(classification_labels: list[str]) -> str:
    in_targets = [lbl for lbl in classification_labels if lbl in TARGET_LABELS]
    if in_targets:
        return min(in_targets, key=lambda lbl: TARGET_LABELS.index(lbl))
    return classification_labels[0]


def apply_inbox_retention(
    gmail_service,
    report: dict[str, Any],
    state: dict[str, Any],
    retention_hours: float = 24.0,
    exempt_labels: set[str] | frozenset[str] | None = None,
    now: datetime | None = None,
    authoritative_inbox: bool = False,
    batch_size: int = 500,
    sleep_fn: Callable[[float], None] = time.sleep,
    max_retries: int = 3,
    base_delay: float = 2.0,
    dry_run: bool = False,
) -> dict[str, Any]:
    """
    Arquiva da INBOX (remove apenas o label INBOX; nunca apaga, nunca remove
    etiquetas de classificação, nunca altera UNREAD) mensagens classificadas
    há mais de `retention_hours` horas, mesmo que não tenham sido lidas.

    Mensagens já classificadas sem registo de hora entram em contagem com a
    hora atual na primeira execução (sem arquivamento em massa).
    """
    current_time = _now_sp(now)
    now_iso = current_time.isoformat()
    exempt = set(exempt_labels or ())
    records = state.setdefault("messages", {})

    labels = report.get("labels", [])
    label_lookup = {label["id"]: label["name"] for label in labels}
    reverse_label_lookup = {label["name"]: label["id"] for label in labels}
    inbox_label_id = reverse_label_lookup.get("INBOX")

    seen_ids: set[str] = set()
    to_archive: list[dict[str, Any]] = []
    counting: list[dict[str, Any]] = []
    seeded: list[dict[str, Any]] = []
    exempt_skipped: list[dict[str, Any]] = []
    cleaned_ids: list[str] = []

    for message in report.get("messages", []):
        msg_id = message.get("id")
        if not msg_id:
            continue
        seen_ids.add(msg_id)
        resolved_labels = [label_lookup.get(lid, lid) for lid in message.get("labelIds", [])]

        if "INBOX" not in resolved_labels:
            if msg_id in records:
                records.pop(msg_id, None)
                cleaned_ids.append(msg_id)
            continue

        classification_labels = [lbl for lbl in resolved_labels if is_classification_label(lbl)]
        if not classification_labels:
            continue

        primary_label = _pick_primary_label(classification_labels)

        if any(lbl in exempt for lbl in classification_labels):
            exempt_skipped.append({
                "message_id": msg_id,
                "subject": message.get("subject"),
                "label": primary_label,
                "reason": "etiqueta isenta",
            })
            continue

        entry = records.get(msg_id)
        classified_dt = _parse_iso_sp(entry.get("classified_at")) if isinstance(entry, dict) else None

        if classified_dt is None:
            records[msg_id] = {
                "label": primary_label,
                "classified_at": now_iso,
            }
            item = {
                "message_id": msg_id,
                "subject": message.get("subject"),
                "label": primary_label,
                "classified_at": now_iso,
                "age_hours": 0.0,
            }
            seeded.append(item)
            counting.append(item)
            continue

        # Mantém sempre o relógio original (não reinicia classified_at)
        age_hours = (current_time - classified_dt).total_seconds() / 3600.0
        item = {
            "message_id": msg_id,
            "subject": message.get("subject"),
            "from": message.get("from"),
            "label": entry.get("label") or primary_label,
            "kept_labels": classification_labels,
            "classified_at": classified_dt.isoformat(),
            "age_hours": round(age_hours, 2),
        }
        if age_hours >= retention_hours:
            to_archive.append(item)
        else:
            counting.append(item)

    if authoritative_inbox:
        for tracked_id in list(records.keys()):
            if tracked_id not in seen_ids:
                records.pop(tracked_id, None)
                cleaned_ids.append(tracked_id)

    archived: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []

    if to_archive:
        if dry_run:
            for item in to_archive:
                archived.append({**item, "dry_run": True})
        elif not inbox_label_id:
            for item in to_archive:
                failed.append({
                    "message_id": item["message_id"],
                    "subject": item.get("subject"),
                    "reason": "label INBOX nao encontrada",
                })
        else:
            effective_batch = max(1, min(batch_size, 1000))
            for start in range(0, len(to_archive), effective_batch):
                chunk = to_archive[start : start + effective_batch]
                chunk_ids = [item["message_id"] for item in chunk]
                try:
                    _batch_remove_inbox(
                        gmail_service,
                        chunk_ids,
                        inbox_label_id,
                        sleep_fn=sleep_fn,
                        max_retries=max_retries,
                        base_delay=base_delay,
                    )
                    for item in chunk:
                        records.pop(item["message_id"], None)
                        archived.append(item)
                except HttpError as exc:
                    status = exc.resp.status if exc.resp else 0
                    if status == 404:
                        # Fallback individual para limpar mensagens inexistentes sem perder o lote
                        _archive_individually(
                            gmail_service,
                            chunk,
                            inbox_label_id,
                            records,
                            archived,
                            cleaned_ids,
                            failed,
                            sleep_fn=sleep_fn,
                            max_retries=max_retries,
                            base_delay=base_delay,
                        )
                    else:
                        logger.warning("Falha no batchModify ao arquivar lote de %d msgs: %s", len(chunk), exc)
                        for item in chunk:
                            failed.append({
                                "message_id": item["message_id"],
                                "subject": item.get("subject"),
                                "reason": f"erro API: {exc}",
                            })
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Falha inesperada ao arquivar lote de %d msgs: %s", len(chunk), exc)
                    for item in chunk:
                        failed.append({
                            "message_id": item["message_id"],
                            "subject": item.get("subject"),
                            "reason": f"erro API: {exc}",
                        })

    logger.info(
        "Retenção inbox (%.1fh): %d arquivadas, %d em contagem (%d novas sem registo), "
        "%d isentas, %d registos limpos, %d falhas.",
        retention_hours,
        len(archived),
        len(counting),
        len(seeded),
        len(exempt_skipped),
        len(cleaned_ids),
        len(failed),
    )

    return {
        "summary": {
            "retention_hours": retention_hours,
            "exempt_labels": sorted(exempt),
            "messages_archived": len(archived),
            "messages_counting": len(counting),
            "messages_seeded": len(seeded),
            "messages_exempt": len(exempt_skipped),
            "records_cleaned": len(cleaned_ids),
            "messages_failed": len(failed),
            "messages_tracked_total": len(records),
        },
        "archived": archived,
        "counting": counting,
        "seeded": seeded,
        "exempt": exempt_skipped,
        "cleaned_ids": cleaned_ids,
        "failed": failed,
    }


def _batch_remove_inbox(
    gmail_service,
    message_ids: list[str],
    inbox_label_id: str,
    sleep_fn: Callable[[float], None],
    max_retries: int,
    base_delay: float,
) -> None:
    last_exc: Exception | None = None
    for attempt in range(max_retries):
        try:
            gmail_service.users().messages().batchModify(
                userId="me",
                body={
                    "ids": message_ids,
                    "removeLabelIds": [inbox_label_id],
                },
            ).execute()
            return
        except HttpError as exc:
            status = exc.resp.status if exc.resp else 0
            if status in _RETRYABLE_STATUS_CODES and attempt < max_retries - 1:
                delay = base_delay * (2 ** attempt)
                logger.warning(
                    "HTTP %d em batchModify (%d msgs, tentativa %d/%d), aguardando %.1fs...",
                    status, len(message_ids), attempt + 1, max_retries, delay,
                )
                sleep_fn(delay)
                last_exc = exc
            else:
                raise
        except Exception as exc:
            if attempt < max_retries - 1:
                delay = base_delay * (2 ** attempt)
                sleep_fn(delay)
                last_exc = exc
            else:
                raise
    if last_exc is not None:
        raise last_exc


def _archive_individually(
    gmail_service,
    chunk: list[dict[str, Any]],
    inbox_label_id: str,
    records: dict[str, Any],
    archived: list[dict[str, Any]],
    cleaned_ids: list[str],
    failed: list[dict[str, Any]],
    sleep_fn: Callable[[float], None],
    max_retries: int,
    base_delay: float,
) -> None:
    for item in chunk:
        msg_id = item["message_id"]
        try:
            _single_remove_inbox(
                gmail_service,
                msg_id,
                inbox_label_id,
                sleep_fn=sleep_fn,
                max_retries=max_retries,
                base_delay=base_delay,
            )
            records.pop(msg_id, None)
            archived.append(item)
        except HttpError as exc:
            status = exc.resp.status if exc.resp else 0
            if status == 404:
                records.pop(msg_id, None)
                cleaned_ids.append(msg_id)
                logger.info("Mensagem %s não existe mais (404); registo removido.", msg_id)
            else:
                failed.append({
                    "message_id": msg_id,
                    "subject": item.get("subject"),
                    "reason": f"erro API: {exc}",
                })
        except Exception as exc:  # noqa: BLE001
            failed.append({
                "message_id": msg_id,
                "subject": item.get("subject"),
                "reason": f"erro API: {exc}",
            })


def _single_remove_inbox(
    gmail_service,
    message_id: str,
    inbox_label_id: str,
    sleep_fn: Callable[[float], None],
    max_retries: int,
    base_delay: float,
) -> None:
    last_exc: Exception | None = None
    for attempt in range(max_retries):
        try:
            gmail_service.users().messages().modify(
                userId="me",
                id=message_id,
                body={
                    "addLabelIds": [],
                    "removeLabelIds": [inbox_label_id],
                },
            ).execute()
            return
        except HttpError as exc:
            status = exc.resp.status if exc.resp else 0
            if status in _RETRYABLE_STATUS_CODES and attempt < max_retries - 1:
                delay = base_delay * (2 ** attempt)
                sleep_fn(delay)
                last_exc = exc
            else:
                raise
    if last_exc is not None:
        raise last_exc
