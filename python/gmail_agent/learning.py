from __future__ import annotations

import json
import logging
import os
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from email.utils import parseaddr
from pathlib import Path
from typing import Any

from .migration import TARGET_LABELS, label_to_target

logger = logging.getLogger(__name__)

LEARNING_TARGETS = TARGET_LABELS

# Prioridade de labels para desempate: labels mais específicas têm prioridade
# BUG-8 corrigido: em vez de usar sempre o primeiro label, usamos o de maior prioridade
_LABEL_PRIORITY = {label: i for i, label in enumerate(LEARNING_TARGETS)}


def load_learning_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return empty_learning_state()
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return empty_learning_state()
    state = empty_learning_state()
    state.update(data)
    if not isinstance(state.get("summary"), dict):
        state["summary"] = empty_learning_state()["summary"]
    for key in ("sender_rules", "domain_rules", "agent_decisions", "manual_corrections"):
        if not isinstance(state.get(key), dict):
            state[key] = {}
    return state


def save_learning_state(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(f"{path.suffix}.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_path, path)


def empty_learning_state() -> dict[str, Any]:
    return {
        "summary": {
            "messages_considered": 0,
            "messages_with_manual_agent_label": 0,
            "manual_corrections": 0,
            "sender_rules": 0,
            "domain_rules": 0,
        },
        "sender_rules": {},
        "domain_rules": {},
        "agent_decisions": {},
        "manual_corrections": {},
    }


def _now_utc(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def record_agent_decisions(
    state: dict[str, Any],
    changed_messages: list[dict[str, Any]],
    now: datetime | None = None,
) -> None:
    """Regista a etiqueta aplicada pelo agente por message_id para detectar correções futuras."""
    now_iso = _now_utc(now).isoformat()
    decisions = state.setdefault("agent_decisions", {})
    corrections = state.setdefault("manual_corrections", {})
    for item in changed_messages:
        msg_id = item.get("message_id")
        target = item.get("applied_target_label")
        if not msg_id or not target or target not in LEARNING_TARGETS:
            continue
        if msg_id in corrections:
            continue
        decisions[msg_id] = {
            "label": target,
            "recorded_at": now_iso,
        }


def get_protected_message_ids(state: dict[str, Any] | None) -> set[str]:
    """IDs de mensagens corrigidas manualmente que o agente não deve reclassificar."""
    if not state:
        return set()
    return set((state.get("manual_corrections") or {}).keys())


def rebuild_learning_state(
    report: dict[str, Any],
    min_sender_hits: int = 2,
    min_domain_hits: int = 3,
    min_confidence: float = 0.8,
    previous_state: dict[str, Any] | None = None,
    learning_days: int = 14,
    now: datetime | None = None,
) -> dict[str, Any]:
    current_time = _now_utc(now)
    now_iso = current_time.isoformat()
    cutoff = current_time - timedelta(days=learning_days)

    prev = previous_state or {}
    agent_decisions: dict[str, dict[str, Any]] = {}
    for msg_id, info in (prev.get("agent_decisions") or {}).items():
        if not isinstance(info, dict):
            continue
        recorded = _parse_iso(info.get("recorded_at"))
        if recorded is None or recorded >= cutoff:
            agent_decisions[msg_id] = dict(info)

    manual_corrections: dict[str, dict[str, Any]] = {}
    for msg_id, info in (prev.get("manual_corrections") or {}).items():
        if not isinstance(info, dict):
            continue
        recorded = _parse_iso(info.get("recorded_at"))
        if recorded is None or recorded >= cutoff:
            manual_corrections[msg_id] = dict(info)

    labels = report.get("labels", [])
    label_lookup = {label["id"]: label["name"] for label in labels}
    sender_counts: dict[str, Counter] = defaultdict(Counter)
    domain_counts: dict[str, Counter] = defaultdict(Counter)

    messages_considered = 0
    messages_with_manual_agent_label = 0
    counted_correction_ids: set[str] = set()

    for message in report.get("messages", []):
        messages_considered += 1
        msg_id = message.get("id")
        resolved_labels = [label_lookup.get(label_id, label_id) for label_id in message.get("labelIds", [])]
        sender_email = extract_sender_email(message.get("from", ""))

        learned_target: str | None = None

        # 1) Correção manual sobre etiqueta anteriormente aplicada pelo agente
        if msg_id and msg_id in manual_corrections:
            prev_manual = manual_corrections[msg_id]
            prev_target = prev_manual.get("target_label")
            updated = _detect_manual_correction(resolved_labels, prev_target)
            if updated:
                manual_corrections[msg_id] = {
                    "target_label": updated,
                    "previous_label": prev_target,
                    "from": sender_email or prev_manual.get("from", ""),
                    "recorded_at": now_iso,
                }
                learned_target = updated
            else:
                learned_target = prev_target
            counted_correction_ids.add(msg_id)
        elif msg_id and msg_id in agent_decisions:
            agent_label = agent_decisions[msg_id].get("label")
            corrected = _detect_manual_correction(resolved_labels, agent_label)
            if corrected and sender_email:
                manual_corrections[msg_id] = {
                    "target_label": corrected,
                    "previous_label": agent_label,
                    "from": sender_email,
                    "recorded_at": now_iso,
                }
                agent_decisions.pop(msg_id, None)
                learned_target = corrected
                counted_correction_ids.add(msg_id)

        # 2) Fallback compatível com etiquetas legadas (ex.: AGENTE/*)
        if not learned_target:
            learned_target = _extract_learning_target(resolved_labels)

        if not learned_target or not sender_email:
            continue

        messages_with_manual_agent_label += 1
        sender_counts[sender_email][learned_target] += 1
        if "@" in sender_email:
            domain_counts[sender_email.split("@", 1)[1]][learned_target] += 1

    # Contabiliza correções manuais recentes que não vieram no lote atual do relatório
    for msg_id, info in manual_corrections.items():
        if msg_id in counted_correction_ids:
            continue
        target = info.get("target_label")
        sender_email = (info.get("from") or "").strip().lower()
        if not target or target not in LEARNING_TARGETS or not sender_email:
            continue
        messages_with_manual_agent_label += 1
        sender_counts[sender_email][target] += 1
        if "@" in sender_email:
            domain_counts[sender_email.split("@", 1)[1]][target] += 1

    sender_rules = _collapse_counters(
        sender_counts,
        min_hits=min_sender_hits,
        min_confidence=min_confidence,
    )
    domain_rules = _collapse_counters(
        domain_counts,
        min_hits=min_domain_hits,
        min_confidence=min_confidence,
    )

    logger.info(
        "Aprendizado: %d mensagens consideradas, %d decisões manuais (%d correções ativas), "
        "%d regras de remetente, %d regras de domínio.",
        messages_considered, messages_with_manual_agent_label,
        len(manual_corrections), len(sender_rules), len(domain_rules),
    )

    return {
        "summary": {
            "messages_considered": messages_considered,
            "messages_with_manual_agent_label": messages_with_manual_agent_label,
            "manual_corrections": len(manual_corrections),
            "sender_rules": len(sender_rules),
            "domain_rules": len(domain_rules),
        },
        "sender_rules": sender_rules,
        "domain_rules": domain_rules,
        "agent_decisions": agent_decisions,
        "manual_corrections": manual_corrections,
    }


def extract_sender_email(sender_value: str) -> str:
    return parseaddr(sender_value or "")[1].strip().lower()


def _detect_manual_correction(resolved_labels: list[str], previous_label: str | None) -> str | None:
    """
    Detecta correção manual: o utilizador removeu `previous_label` e aplicou
    outra etiqueta de `LEARNING_TARGETS`. Se `previous_label` ainda estiver
    presente, não trata como correção manual (evita colisão com filtros antigos).
    """
    if not previous_label:
        return None
    current_targets = [label for label in resolved_labels if label in LEARNING_TARGETS]
    if not current_targets or previous_label in current_targets:
        return None
    return min(current_targets, key=lambda lbl: _LABEL_PRIORITY.get(lbl, len(LEARNING_TARGETS)))


def _extract_learning_target(resolved_labels: list[str]) -> str | None:
    """
    Compatibilidade para etiquetas legadas (AGENTE/* etc.), ignorando labels
    TARGET já aplicadas automaticamente pelo sistema quando não há registo de
    correção manual.
    """
    preferred = [
        normalized
        for label in resolved_labels
        if label not in LEARNING_TARGETS
        and (normalized := label_to_target(label)) in LEARNING_TARGETS
    ]
    if not preferred:
        return None
    return min(preferred, key=lambda lbl: _LABEL_PRIORITY.get(lbl, len(LEARNING_TARGETS)))


def _collapse_counters(
    counter_map: dict[str, Counter],
    min_hits: int,
    min_confidence: float,
) -> dict[str, dict[str, Any]]:
    collapsed = {}
    for key, counts in counter_map.items():
        if not counts:
            continue
        most_common = counts.most_common(2)
        winner, winner_count = most_common[0]
        runner_up_count = most_common[1][1] if len(most_common) > 1 else 0
        total = sum(counts.values())
        confidence = winner_count / total
        if winner_count < min_hits:
            continue
        if winner_count <= runner_up_count:
            continue
        if confidence < min_confidence:
            continue
        collapsed[key] = {
            "target_label": winner,
            "hits": winner_count,
            "confidence": confidence,
            "alternatives": dict(counts),
        }
    return collapsed
