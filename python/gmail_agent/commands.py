from __future__ import annotations

import logging
from pathlib import Path

from .autopilot import (
    build_autopilot_snapshot,
    build_autopilot_plan,
    read_state,
    render_autopilot_plan,
    render_autopilot_report,
    render_autopilot_run,
    run_autopilot,
    write_state,
)
from .config import load_config
from .cleanup import build_label_cleanup_plan, execute_label_cleanup_plan
from .google_clients import build_all_services, build_gmail_service
from .housekeeping import apply_reports_retention, rotate_log_file
from .inventory import analyze_workspace, fetch_filters, fetch_labels
from .learning import (
    get_protected_message_ids,
    load_learning_state,
    rebuild_learning_state,
    record_agent_decisions,
    save_learning_state,
)
from .migration import (
    apply_learning_state,
    build_reclassification_plan,
    execute_reclassification_plan,
)
from .reporting import ensure_reports_dir, utc_stamp, write_json, write_markdown
from .retention import (
    apply_inbox_retention,
    load_retention_state,
    register_classified_messages,
    save_retention_state,
)

logger = logging.getLogger(__name__)


def run_health_check() -> tuple[bool, str]:
    """Verifica se o token OAuth está válido e a conexão à API Gmail funciona."""
    config = load_config()
    logger.info("Iniciando health check...")
    try:
        gmail_service, _ = build_all_services(config)
        profile = gmail_service.users().getProfile(userId="me").execute()
        email = profile.get("emailAddress", "desconhecido")
        total = profile.get("messagesTotal", 0)
        result = (
            f"✅ Health check OK\n"
            f"   Conta: {email}\n"
            f"   Total de mensagens: {total}\n"
            f"   Token: válido"
        )
        logger.info("Health check OK: %s (%d mensagens)", email, total)
        return True, result
    except Exception as exc:
        result = f"❌ Health check FALHOU: {exc}"
        logger.error("Health check falhou: %s", exc)
        return False, result


def run_analyze(max_messages: int) -> tuple[Path, Path]:
    config = load_config()
    ensure_reports_dir(config.reports_dir)
    gmail_service, people_service = build_all_services(config)

    report = analyze_workspace(
        gmail_service=gmail_service,
        people_service=people_service,
        config=config,
        max_messages=max_messages,
    )

    stamp = utc_stamp()
    json_path = config.reports_dir / f"analysis-{stamp}.json"
    md_path = config.reports_dir / f"analysis-{stamp}.md"
    write_json(json_path, report)
    write_markdown(md_path, _render_markdown_summary(report, max_messages))
    return json_path, md_path


def run_reclassify_dry_run(limit: int) -> str:
    config = load_config()
    ensure_reports_dir(config.reports_dir)
    gmail_service, people_service = build_all_services(config)

    report = analyze_workspace(
        gmail_service=gmail_service,
        people_service=people_service,
        config=config,
        max_messages=limit,
    )
    plan = build_reclassification_plan(report)

    stamp = utc_stamp()
    json_path = config.reports_dir / f"reclassify-dry-run-{stamp}.json"
    md_path = config.reports_dir / f"reclassify-dry-run-{stamp}.md"
    write_json(json_path, plan)
    write_markdown(md_path, _render_reclassify_dry_run(plan))
    return f"Relatorios gerados:\n- {json_path}\n- {md_path}"


def run_cleanup_dry_run() -> str:
    config = load_config()
    ensure_reports_dir(config.reports_dir)
    gmail_service, people_service = build_all_services(config)

    report = analyze_workspace(
        gmail_service=gmail_service,
        people_service=people_service,
        config=config,
        max_messages=500,
    )
    report["reclassification_plan"] = build_reclassification_plan(report)
    plan = build_label_cleanup_plan(report)

    stamp = utc_stamp()
    json_path = config.reports_dir / f"cleanup-dry-run-{stamp}.json"
    md_path = config.reports_dir / f"cleanup-dry-run-{stamp}.md"
    write_json(json_path, plan)
    write_markdown(md_path, _render_cleanup_dry_run(plan))
    return f"Relatorios gerados:\n- {json_path}\n- {md_path}"


def run_reclassify(limit: int) -> str:
    config = load_config()
    ensure_reports_dir(config.reports_dir)
    gmail_service, people_service = build_all_services(config)

    report = analyze_workspace(
        gmail_service=gmail_service,
        people_service=people_service,
        config=config,
        max_messages=limit,
    )
    result = execute_reclassification_plan(
        gmail_service=gmail_service,
        report=report,
        limit=limit,
    )

    stamp = utc_stamp()
    json_path = config.reports_dir / f"reclassify-{stamp}.json"
    md_path = config.reports_dir / f"reclassify-{stamp}.md"
    write_json(json_path, result)
    write_markdown(md_path, _render_reclassify_result(result))
    return f"Relatorios gerados:\n- {json_path}\n- {md_path}"


def run_reclassify_label(label_name: str, limit: int) -> str:
    config = load_config()
    ensure_reports_dir(config.reports_dir)
    gmail_service, people_service = build_all_services(config)

    query = f'label:"{label_name}"'
    report = analyze_workspace(
        gmail_service=gmail_service,
        people_service=people_service,
        config=config,
        max_messages=limit,
        query=query,
    )
    result = execute_reclassification_plan(
        gmail_service=gmail_service,
        report=report,
        limit=limit,
    )
    result["source_label"] = label_name

    stamp = utc_stamp()
    safe_label_name = (
        label_name.replace("/", "-")
        .replace("[", "")
        .replace("]", "")
        .replace(" ", "_")
    )
    json_path = config.reports_dir / f"reclassify-label-{safe_label_name}-{stamp}.json"
    md_path = config.reports_dir / f"reclassify-label-{safe_label_name}-{stamp}.md"
    write_json(json_path, result)
    write_markdown(md_path, _render_reclassify_label_result(result))
    return f"Relatorios gerados:\n- {json_path}\n- {md_path}"


def run_migrate_profi_labels(limit_per_label: int) -> str:
    config = load_config()
    ensure_reports_dir(config.reports_dir)
    gmail_service = build_gmail_service(config)

    label_pairs = [
        ("01_PROFISSIONAL/TRABALHO", "01_PROFI/TRABALHO"),
        ("01_PROFISSIONAL/PROJETOS-PJ", "01_PROFI/PROJETOS-PJ"),
        ("01_PROFISSIONAL/VAGAS", "01_PROFI/VAGAS"),
        ("01_PROFISSIONAL/CANDIDATURAS", "01_PROFI/CANDIDATURAS"),
    ]
    labels = gmail_service.users().labels().list(userId="me").execute().get("labels", [])
    label_ids = {label["name"]: label["id"] for label in labels}
    runs = []

    for source_label, target_label in label_pairs:
        source_id = label_ids.get(source_label)
        target_id = label_ids.get(target_label)

        if not source_id:
            runs.append(_profi_label_run(source_label, target_label, "source_missing"))
            continue
        if not target_id:
            created = gmail_service.users().labels().create(
                userId="me",
                body={
                    "name": target_label,
                    "labelListVisibility": "labelShow",
                    "messageListVisibility": "show",
                },
            ).execute()
            target_id = created["id"]
            label_ids[target_label] = target_id

        changed = []
        skipped = []
        page_token = None
        examined = 0

        while examined < limit_per_label:
            response = gmail_service.users().messages().list(
                userId="me",
                labelIds=[source_id],
                maxResults=min(100, limit_per_label - examined),
                pageToken=page_token,
            ).execute()
            messages = response.get("messages", [])
            if not messages:
                break

            for message in messages:
                examined += 1
                try:
                    gmail_service.users().messages().modify(
                        userId="me",
                        id=message["id"],
                        body={
                            "addLabelIds": [target_id],
                            "removeLabelIds": [source_id],
                        },
                    ).execute()
                    changed.append({"message_id": message["id"]})
                except Exception as exc:  # noqa: BLE001
                    skipped.append({"message_id": message.get("id"), "reason": str(exc)})

            page_token = response.get("nextPageToken")
            if not page_token:
                break

        deleted_source_label = False
        delete_error = ""
        try:
            source_details = gmail_service.users().labels().get(userId="me", id=source_id).execute()
            if source_details.get("messagesTotal", 0) == 0 and source_details.get("threadsTotal", 0) == 0:
                gmail_service.users().labels().delete(userId="me", id=source_id).execute()
                deleted_source_label = True
        except Exception as exc:  # noqa: BLE001
            delete_error = str(exc)

        runs.append(
            {
                "source_label": source_label,
                "target_label": target_label,
                "deleted_source_label": deleted_source_label,
                "delete_error": delete_error,
                "summary": {
                    "messages_requested": limit_per_label,
                    "messages_examined": examined,
                    "messages_changed": len(changed),
                    "messages_skipped": len(skipped),
                },
                "changed": changed[:30],
                "skipped": skipped[:30],
            }
        )

    summary = {
        "labels_processed": len(runs),
        "messages_requested_per_label": limit_per_label,
        "messages_examined": sum(item.get("summary", {}).get("messages_examined", 0) for item in runs),
        "messages_changed": sum(item.get("summary", {}).get("messages_changed", 0) for item in runs),
        "messages_skipped": sum(item.get("summary", {}).get("messages_skipped", 0) for item in runs),
    }
    payload = {"summary": summary, "runs": runs}

    stamp = utc_stamp()
    json_path = config.reports_dir / f"migrate-profi-labels-{stamp}.json"
    md_path = config.reports_dir / f"migrate-profi-labels-{stamp}.md"
    write_json(json_path, payload)
    write_markdown(md_path, _render_migrate_profi_labels_result(payload))
    return f"Relatorios gerados:\n- {json_path}\n- {md_path}"


def _profi_label_run(source_label: str, target_label: str, reason: str) -> dict:
    return {
        "source_label": source_label,
        "target_label": target_label,
        "deleted_source_label": False,
        "delete_error": "",
        "summary": {
            "messages_requested": 0,
            "messages_examined": 0,
            "messages_changed": 0,
            "messages_skipped": 1,
        },
        "changed": [],
        "skipped": [{"reason": reason}],
    }


def run_reclassify_query(query: str, limit: int) -> str:
    config = load_config()
    ensure_reports_dir(config.reports_dir)
    gmail_service, people_service = build_all_services(config)

    report = analyze_workspace(
        gmail_service=gmail_service,
        people_service=people_service,
        config=config,
        max_messages=limit,
        query=query,
    )
    result = execute_reclassification_plan(
        gmail_service=gmail_service,
        report=report,
        limit=limit,
    )
    result["source_query"] = query

    stamp = utc_stamp()
    json_path = config.reports_dir / f"reclassify-query-{stamp}.json"
    md_path = config.reports_dir / f"reclassify-query-{stamp}.md"
    write_json(json_path, result)
    write_markdown(md_path, _render_reclassify_result(result))
    return f"Relatorios gerados:\n- {json_path}\n- {md_path}"


def run_cleanup_labels(limit: int | None) -> str:
    config = load_config()
    ensure_reports_dir(config.reports_dir)
    gmail_service, people_service = build_all_services(config)

    report = analyze_workspace(
        gmail_service=gmail_service,
        people_service=people_service,
        config=config,
        max_messages=500,
    )
    report["reclassification_plan"] = build_reclassification_plan(report)
    plan = build_label_cleanup_plan(report)
    result = execute_label_cleanup_plan(gmail_service, plan, limit=limit)

    stamp = utc_stamp()
    json_path = config.reports_dir / f"cleanup-labels-{stamp}.json"
    md_path = config.reports_dir / f"cleanup-labels-{stamp}.md"
    write_json(json_path, result)
    write_markdown(md_path, _render_cleanup_labels_result(result))
    return f"Relatorios gerados:\n- {json_path}\n- {md_path}"


def run_housekeeping(apply: bool = False) -> str:
    """Simula (padrão) ou aplica rotação de log e retenção de relatórios."""
    config = load_config()
    dry_run = not apply
    log_result = rotate_log_file(
        config.state_dir / "maintain-recent.log",
        max_mb=config.log_max_mb,
        keep_backups=config.log_keep_backups,
        dry_run=dry_run,
    )
    reports_result = apply_reports_retention(
        config.reports_dir,
        retention_days=config.reports_retention_days,
        max_files=config.reports_max_files,
        dry_run=dry_run,
    )
    mode = "APLICADO" if apply else "SIMULACAO (nada foi apagado)"
    lines = [
        f"Housekeeping [{mode}]",
        f"- Log: {log_result['log_path']} ({log_result['size_mb']} MB, limite {log_result['max_mb']} MB, precisa rotacao={log_result['needs_rotation']}, backups a remover={len(log_result['backups_to_delete'])})",
        f"- Relatorios: {reports_result['total_files']} ficheiros ({reports_result['total_mb']} MB) | manter={reports_result['keep_count']} | remover={reports_result['delete_count']} ({reports_result['delete_mb']} MB) [retencao={reports_result['retention_days']}d, max={reports_result['max_files']}]",
    ]
    if dry_run and reports_result["to_delete"]:
        sample = reports_result["to_delete"][:5]
        lines.append("- Amostra do que sairia:")
        for item in sample:
            lines.append(f"  - {Path(item['path']).name} ({item['reason']})")
    return "\n".join(lines)


def run_maintain_recent(
    limit: int,
    recent_days: int,
    learning_days: int,
    dry_run: bool = False,
) -> str:
    config = load_config()
    ensure_reports_dir(config.reports_dir)
    config.state_dir.mkdir(parents=True, exist_ok=True)
    logger.info(
        "run_maintain_recent: limit=%d, recent_days=%d, learning_days=%d, dry_run=%s",
        limit, recent_days, learning_days, dry_run,
    )
    gmail_service = build_gmail_service(config)

    # Carrega labels e filtros uma única vez e reutiliza em todas as etapas.
    shared_labels = fetch_labels(gmail_service)
    shared_filters = fetch_filters(gmail_service)

    # Carrega a caixa de entrada uma única vez: serve para priorização e retenção de 24h.
    retention_limit = max(limit * 3, 1000)
    inbox_report = analyze_workspace(
        gmail_service=gmail_service,
        people_service=None,
        config=config,
        max_messages=retention_limit,
        query="in:inbox",
        include_filters=False,
        include_contacts=False,
        labels=shared_labels,
        filters=shared_filters,
    )
    inbox_messages = inbox_report.get("messages", [])
    message_cache = {m["id"]: m for m in inbox_messages if m.get("id")}

    # Uma única consulta temporal cobre aprendizagem e overflow (quando recent_days > learning_days).
    window_days = max(learning_days, recent_days)
    window_max = max(1000, limit)
    window_report = analyze_workspace(
        gmail_service=gmail_service,
        people_service=None,
        config=config,
        max_messages=window_max,
        query=f"newer_than:{window_days}d",
        include_filters=False,
        include_contacts=False,
        labels=shared_labels,
        filters=shared_filters,
        existing_messages_by_id=message_cache,
    )
    window_messages = window_report.get("messages", [])

    learning_report = {
        **window_report,
        "messages": window_messages[:1000],
    }
    previous_learning_state = load_learning_state(config.learning_rules_file)
    learning_state = rebuild_learning_state(
        learning_report,
        previous_state=previous_learning_state,
        learning_days=learning_days,
    )
    if not dry_run:
        save_learning_state(config.learning_rules_file, learning_state)
    apply_learning_state(learning_state)

    merged_messages = []
    seen_ids = set()
    for message in inbox_messages + window_messages:
        message_id = message.get("id")
        if not message_id or message_id in seen_ids:
            continue
        seen_ids.add(message_id)
        merged_messages.append(message)
        if len(merged_messages) >= limit:
            break
    recent_report = {
        **window_report,
        "messages": merged_messages,
        "summary": {
            **window_report.get("summary", {}),
            "messages_sampled": len(merged_messages),
        },
    }

    result = execute_reclassification_plan(
        gmail_service=gmail_service,
        report=recent_report,
        limit=limit,
        protected_message_ids=get_protected_message_ids(learning_state),
        dry_run=dry_run,
    )
    if not dry_run:
        record_agent_decisions(learning_state, result.get("changed", []))
        save_learning_state(config.learning_rules_file, learning_state)

    retention_state = load_retention_state(config.inbox_retention_file)
    register_classified_messages(retention_state, result.get("changed", []))
    retention_result = apply_inbox_retention(
        gmail_service=gmail_service,
        report=inbox_report,
        state=retention_state,
        retention_hours=config.inbox_retention_hours,
        exempt_labels=config.inbox_exempt_labels,
        authoritative_inbox=len(inbox_messages) < retention_limit,
        dry_run=dry_run,
    )
    if not dry_run:
        save_retention_state(config.inbox_retention_file, retention_state)

    payload = {
        "dry_run": dry_run,
        "summary": result.get("summary", {}),
        "inbox_retention_summary": retention_result.get("summary", {}),
        "inbox_retention_file": str(config.inbox_retention_file),
        "stale_cleanup_summary": retention_result.get("summary", {}),
        "learning_summary": learning_state.get("summary", {}),
        "learning_rules_file": str(config.learning_rules_file),
        "changed": result.get("changed", []),
        "skipped": result.get("skipped", []),
        "inbox_retention_archived": retention_result.get("archived", []),
        "inbox_retention_counting": retention_result.get("counting", []),
        "stale_archived": retention_result.get("archived", []),
        "stale_skipped": retention_result.get("exempt", []),
    }

    stamp = utc_stamp()
    prefix = "maintain-recent-dry-run" if dry_run else "maintain-recent"
    json_path = config.reports_dir / f"{prefix}-{stamp}.json"
    md_path = config.reports_dir / f"{prefix}-{stamp}.md"
    write_json(json_path, payload)
    write_markdown(md_path, _render_maintain_recent_result(payload, recent_days, learning_days))
    return f"Relatorios gerados:\n- {json_path}\n- {md_path}\n- {config.learning_rules_file}\n- {config.inbox_retention_file}"


def run_autopilot_plan() -> str:
    config = load_config()
    ensure_reports_dir(config.reports_dir)
    gmail_service, people_service = build_all_services(config)

    report = build_autopilot_snapshot(
        gmail_service=gmail_service,
        people_service=people_service,
        config=config,
    )
    plan = build_autopilot_plan(report)

    stamp = utc_stamp()
    json_path = config.reports_dir / f"autopilot-plan-{stamp}.json"
    md_path = config.reports_dir / f"autopilot-plan-{stamp}.md"
    write_json(json_path, plan)
    write_markdown(md_path, render_autopilot_plan(plan))
    return f"Relatorios gerados:\n- {json_path}\n- {md_path}"


def run_autopilot_command(cycles: int, batch_per_label: int) -> str:
    config = load_config()
    ensure_reports_dir(config.reports_dir)
    gmail_service, people_service = build_all_services(config)

    result = run_autopilot(
        gmail_service=gmail_service,
        people_service=people_service,
        config=config,
        cycles=cycles,
        batch_per_label=batch_per_label,
    )

    stamp = utc_stamp()
    json_path = config.reports_dir / f"autopilot-run-{stamp}.json"
    md_path = config.reports_dir / f"autopilot-run-{stamp}.md"
    state_path = config.reports_dir / "autopilot-state.json"
    write_json(json_path, result)
    write_markdown(md_path, render_autopilot_run(result))
    write_state(state_path, result)
    return f"Relatorios gerados:\n- {json_path}\n- {md_path}\n- {state_path}"


def run_autopilot_report() -> str:
    config = load_config()
    ensure_reports_dir(config.reports_dir)
    gmail_service, people_service = build_all_services(config)

    report = build_autopilot_snapshot(
        gmail_service=gmail_service,
        people_service=people_service,
        config=config,
    )
    cleanup_plan = build_label_cleanup_plan(report)
    state_path = config.reports_dir / "autopilot-state.json"
    state = read_state(state_path)

    stamp = utc_stamp()
    json_path = config.reports_dir / f"autopilot-report-{stamp}.json"
    md_path = config.reports_dir / f"autopilot-report-{stamp}.md"
    payload = {
        "report_summary": report.get("summary", {}),
        "cleanup_summary": cleanup_plan.get("summary", {}),
        "ready_to_delete": cleanup_plan.get("ready_to_delete", []),
        "review_before_delete": cleanup_plan.get("review_before_delete", []),
        "autopilot_state_summary": (state or {}).get("summary", {}),
    }
    write_json(json_path, payload)
    write_markdown(md_path, render_autopilot_report(report, cleanup_plan, state=state))
    return f"Relatorios gerados:\n- {json_path}\n- {md_path}"


def _render_markdown_summary(report: dict, max_messages: int) -> str:
    summary = report["summary"]
    recommendations = report.get("recommendations", [])
    top_labels = report.get("label_usage_resolved", [])[:12]
    label_analysis = report.get("label_analysis", {})
    filter_analysis = report.get("filter_analysis", {})
    proposed = report.get("proposed_structure", {})

    lines = [
        "# Relatorio de Analise do Gmail",
        "",
        f"- Mensagens analisadas na amostra: {summary['messages_sampled']} de ate {max_messages}",
        f"- Labels totais: {summary['labels_total']}",
        f"- Filtros totais: {summary['filters_total']}",
        f"- Contatos totais: {summary['contacts_total']}",
        "",
        "## Labels mais presentes na amostra",
        "",
    ]

    if top_labels:
        for item in top_labels:
            lines.append(f"- `{item['name']}` (`{item['id']}`): {item['count']} mensagens")
    else:
        lines.append("- Nenhuma label encontrada na amostra.")

    lines.extend(["", "## Estrutura atual de labels", ""])
    lines.append(f"- Labels de sistema: {label_analysis.get('system_labels_total', 0)}")
    lines.append(f"- Labels personalizadas: {label_analysis.get('user_labels_total', 0)}")

    grouped_prefixes = label_analysis.get("grouped_prefixes", [])[:10]
    if grouped_prefixes:
        lines.extend(["", "### Grupos de labels", ""])
        for item in grouped_prefixes:
            lines.append(f"- `{item['prefix']}`: {item['count']} labels")

    legacy_candidates = label_analysis.get("legacy_candidates", [])[:12]
    if legacy_candidates:
        lines.extend(["", "### Labels antigas prioritarias para revisao", ""])
        for item in legacy_candidates:
            lines.append(f"- `{item['name']}`: {item['usage_in_sample']} ocorrencias na amostra")

    duplicate_groups = filter_analysis.get("duplicate_groups", [])[:10]
    lines.extend(["", "## Redundancias detectadas em filtros", ""])
    if duplicate_groups:
        for item in duplicate_groups:
            lines.append(f"- {item['count']} filtros compartilham a assinatura `{item['signature']}`")
    else:
        lines.append("- Nenhum grupo duplicado foi encontrado na amostra de filtros normalizados.")

    repeated_senders = filter_analysis.get("repeated_senders", [])[:10]
    if repeated_senders:
        lines.extend(["", "### Remetentes com muitos filtros", ""])
        for item in repeated_senders:
            lines.append(f"- `{item['from']}` aparece em {item['count']} filtros")

    lines.extend(["", "## Nova estrutura recomendada", ""])
    for item in proposed.get("root_labels", []):
        lines.append(f"- `{item}`")

    lines.extend(["", "## Regras de migracao recomendadas", ""])
    for item in proposed.get("rules", []):
        lines.append(f"- {item}")

    lines.extend(["", "## Recomendacoes iniciais", ""])
    for recommendation in recommendations:
        lines.append(f"- {recommendation}")

    return "\n".join(lines) + "\n"


def _render_reclassify_dry_run(plan: dict) -> str:
    summary = plan.get("summary", {})
    mapping = plan.get("legacy_mapping", [])
    sampled_actions = plan.get("sampled_actions", [])

    lines = [
        "# Dry Run de Reclassificacao",
        "",
        f"- Mensagens consideradas: {summary.get('messages_considered', 0)}",
        f"- Mensagens com acao sugerida: {summary.get('messages_with_action', 0)}",
        "",
        "## Contagem por label alvo",
        "",
    ]

    by_target = summary.get("messages_by_target_label", {})
    if by_target:
        for label, count in by_target.items():
            lines.append(f"- `{label}`: {count} mensagens")
    else:
        lines.append("- Nenhuma acao sugerida.")

    lines.extend(["", "## Mapeamento de labels antigas", ""])
    for item in mapping[:20]:
        lines.append(
            f"- `{item['source_label_name']}` -> `{item['suggested_target_label']}` "
            f"({item['usage_in_sample']} ocorrencias na amostra)"
        )

    lines.extend(["", "## Acoes de migracao", ""])
    for rule in plan.get("migration_rules", []):
        lines.append(f"- {rule}")

    lines.extend(["", "## Amostra de acoes por mensagem", ""])
    for item in sampled_actions[:25]:
        remove_labels = ", ".join(item.get("remove_labels", [])) or "nenhuma"
        lines.append(
            f"- `{item['subject'] or 'Sem assunto'}` -> aplicar `{item['target_label']}` e remover `{remove_labels}`"
        )

    return "\n".join(lines) + "\n"


def _render_reclassify_result(result: dict) -> str:
    summary = result.get("summary", {})
    changed = result.get("changed", [])
    skipped = result.get("skipped", [])

    lines = [
        "# Reclassificacao Executada",
        "",
        f"- Mensagens solicitadas: {summary.get('messages_requested', 0)}",
        f"- Mensagens examinadas: {summary.get('messages_examined', 0)}",
        f"- Mensagens alteradas: {summary.get('messages_changed', 0)}",
        f"- Mensagens ignoradas: {summary.get('messages_skipped', 0)}",
        "",
        "## Amostra de mensagens alteradas",
        "",
    ]

    if changed:
        for item in changed[:30]:
            removed = ", ".join(item.get("removed_label_names", [])) or "nenhuma"
            archived = " e arquivada da caixa de entrada" if item.get("archived_from_inbox") else ""
            lines.append(
                f"- `{item['subject'] or 'Sem assunto'}` -> aplicada `{item['applied_target_label']}`{archived}; removidas `{removed}`"
            )
    else:
        lines.append("- Nenhuma mensagem foi alterada.")

    lines.extend(["", "## Amostra de mensagens ignoradas", ""])
    if skipped:
        for item in skipped[:20]:
            lines.append(f"- `{item['subject'] or 'Sem assunto'}` -> {item['reason']}")
    else:
        lines.append("- Nenhuma mensagem foi ignorada.")

    return "\n".join(lines) + "\n"


def _render_cleanup_dry_run(plan: dict) -> str:
    summary = plan.get("summary", {})
    ready = plan.get("ready_to_delete", [])
    review = plan.get("review_before_delete", [])

    lines = [
        "# Dry Run de Limpeza de Labels",
        "",
        f"- Labels prontas para exclusao: {summary.get('ready_to_delete_count', 0)}",
        f"- Labels para revisar antes da exclusao: {summary.get('review_before_delete_count', 0)}",
        f"- Labels mantidas: {summary.get('keep_count', 0)}",
        "",
        "## Labels prontas para exclusao",
        "",
    ]

    if ready:
        for item in ready[:50]:
            lines.append(
                f"- `{item['name']}` ({item['messagesTotal']} mensagens, {item['threadsTotal']} threads)"
            )
    else:
        lines.append("- Nenhuma label pronta para exclusao segura neste momento.")

    lines.extend(["", "## Labels que ainda precisam de revisao", ""])
    if review:
        for item in review[:50]:
            lines.append(
                f"- `{item['name']}` ({item['messagesTotal']} mensagens, {item['threadsTotal']} threads)"
            )
    else:
        lines.append("- Nenhuma label pendente de revisao.")

    lines.extend(["", "## Regras desta fase", ""])
    for rule in plan.get("rules", []):
        lines.append(f"- {rule}")

    return "\n".join(lines) + "\n"


def _render_cleanup_labels_result(result: dict) -> str:
    summary = result.get("summary", {})
    deleted = result.get("deleted", [])
    failed = result.get("failed", [])

    lines = [
        "# Limpeza de Labels Executada",
        "",
        f"- Labels solicitadas para exclusao: {summary.get('requested', 0)}",
        f"- Labels excluidas: {summary.get('deleted', 0)}",
        f"- Falhas: {summary.get('failed', 0)}",
        "",
        "## Labels excluidas",
        "",
    ]

    if deleted:
        for item in deleted:
            lines.append(f"- `{item['name']}`")
    else:
        lines.append("- Nenhuma label foi excluida.")

    lines.extend(["", "## Falhas", ""])
    if failed:
        for item in failed:
            lines.append(f"- `{item['name']}` -> {item['error']}")
    else:
        lines.append("- Nenhuma falha.")

    return "\n".join(lines) + "\n"


def _render_reclassify_label_result(result: dict) -> str:
    summary = result.get("summary", {})
    source_label = result.get("source_label", "")
    changed = result.get("changed", [])
    skipped = result.get("skipped", [])

    lines = [
        "# Reclassificacao por Label",
        "",
        f"- Label de origem: `{source_label}`",
        f"- Mensagens solicitadas: {summary.get('messages_requested', 0)}",
        f"- Mensagens examinadas: {summary.get('messages_examined', 0)}",
        f"- Mensagens alteradas: {summary.get('messages_changed', 0)}",
        f"- Mensagens ignoradas: {summary.get('messages_skipped', 0)}",
        "",
        "## Amostra de mensagens alteradas",
        "",
    ]

    if changed:
        for item in changed[:30]:
            removed = ", ".join(item.get("removed_label_names", [])) or "nenhuma"
            archived = " e arquivada da caixa de entrada" if item.get("archived_from_inbox") else ""
            lines.append(
                f"- `{item['subject'] or 'Sem assunto'}` -> aplicada `{item['applied_target_label']}`{archived}; removidas `{removed}`"
            )
    else:
        lines.append("- Nenhuma mensagem foi alterada.")

    lines.extend(["", "## Amostra de mensagens ignoradas", ""])
    if skipped:
        for item in skipped[:20]:
            lines.append(f"- `{item['subject'] or 'Sem assunto'}` -> {item['reason']}")
    else:
        lines.append("- Nenhuma mensagem foi ignorada.")

    return "\n".join(lines) + "\n"


def _render_migrate_profi_labels_result(payload: dict) -> str:
    summary = payload.get("summary", {})
    runs = payload.get("runs", [])

    lines = [
        "# Migracao 01_PROFISSIONAL para 01_PROFI",
        "",
        f"- Labels processadas: {summary.get('labels_processed', 0)}",
        f"- Limite por label: {summary.get('messages_requested_per_label', 0)}",
        f"- Mensagens examinadas: {summary.get('messages_examined', 0)}",
        f"- Mensagens alteradas: {summary.get('messages_changed', 0)}",
        f"- Mensagens ignoradas: {summary.get('messages_skipped', 0)}",
        "",
        "## Resultado por label",
        "",
    ]

    for run in runs:
        run_summary = run.get("summary", {})
        deleted = "excluida" if run.get("deleted_source_label") else "mantida"
        delete_error = f"; erro ao excluir: {run.get('delete_error')}" if run.get("delete_error") else ""
        lines.append(
            f"- `{run.get('source_label', '')}`: "
            f"{run_summary.get('messages_changed', 0)} alteradas, "
            f"{run_summary.get('messages_skipped', 0)} ignoradas; label antiga {deleted}{delete_error}"
        )

    lines.extend(["", "## Proximo passo", ""])
    lines.append("Rodar `gmail-agent cleanup-labels --limit 20` depois que as labels antigas estiverem vazias.")

    return "\n".join(lines) + "\n"


def _render_maintain_recent_result(payload: dict, recent_days: int, learning_days: int) -> str:
    summary = payload.get("summary", {})
    retention_summary = payload.get("inbox_retention_summary") or payload.get("stale_cleanup_summary", {})
    learning_summary = payload.get("learning_summary", {})
    changed = payload.get("changed", [])
    skipped = payload.get("skipped", [])
    archived = payload.get("inbox_retention_archived") or payload.get("stale_archived", [])
    retention_hours = retention_summary.get("retention_hours", 24)

    title = "# Simulacao (DRY RUN) - Manutencao de Emails Recentes" if payload.get("dry_run") else "# Manutencao de Emails Recentes"
    lines = [
        title,
        "",
        f"- Janela de manutencao: ultimos {recent_days} dia(s)",
        f"- Janela de aprendizado: ultimos {learning_days} dia(s)",
        f"- Mensagens examinadas: {summary.get('messages_examined', 0)}",
        f"- Mensagens alteradas: {summary.get('messages_changed', 0)}",
        f"- Mensagens ignoradas: {summary.get('messages_skipped', 0)}",
        f"- Regras derivadas de filtros consideradas: {summary.get('filter_rules_considered', 0)}",
        f"- Regra de retencao da inbox ({retention_hours}h): {retention_summary.get('messages_archived', 0)} arquivadas, {retention_summary.get('messages_counting', 0)} em contagem (<{retention_hours}h na caixa), {retention_summary.get('messages_seeded', 0)} antigas iniciadas em contagem, {retention_summary.get('records_cleaned', 0)} registos limpos",
        "",
        "## Aprendizado aplicado",
        "",
        f"- Mensagens recentes consideradas para aprender: {learning_summary.get('messages_considered', 0)}",
        f"- Mensagens com label de classificacao aproveitadas como decisao manual: {learning_summary.get('messages_with_manual_agent_label', 0)}",
        f"- Correcoes manuais ativas protegidas (ultimos {learning_days} dias): {learning_summary.get('manual_corrections', 0)}",
        f"- Regras por remetente aprendidas: {learning_summary.get('sender_rules', 0)}",
        f"- Regras por dominio aprendidas: {learning_summary.get('domain_rules', 0)}",
        "",
        "## Amostra de mensagens alteradas",
        "",
    ]

    if changed:
        for item in changed[:25]:
            removed = ", ".join(item.get("removed_label_names", [])) or "nenhuma"
            archived = " e arquivada da caixa de entrada" if item.get("archived_from_inbox") else ""
            lines.append(
                f"- `{item['subject'] or 'Sem assunto'}` -> aplicada `{item['applied_target_label']}`{archived}; removidas `{removed}`"
            )
    else:
        lines.append("- Nenhuma mensagem recente precisou de alteracao.")

    lines.extend(["", "## Amostra de mensagens ignoradas", ""])
    if skipped:
        for item in skipped[:15]:
            lines.append(f"- `{item['subject'] or 'Sem assunto'}` -> {item['reason']}")
    else:
        lines.append("- Nenhuma mensagem foi ignorada.")

    lines.extend(["", f"## Amostra de arquivamento pela regra de {retention_hours}h", ""])
    if archived:
        for item in archived[:20]:
            label = item.get("label") or (", ".join(item.get("kept_labels", [])) or "nenhuma")
            lines.append(
                f"- `{item['subject'] or 'Sem assunto'}` | etiqueta `{label}` -> arquivada da inbox"
            )
    else:
        lines.append(f"- Nenhuma mensagem ultrapassou {retention_hours}h na caixa de entrada nesta execucao.")

    return "\n".join(lines) + "\n"


def run_generate_filters() -> str:
    from .filters import build_filters_xml
    from .reporting import ensure_reports_dir, utc_stamp
    
    config = load_config()
    ensure_reports_dir(config.reports_dir)
    stamp = utc_stamp()
    xml_path = config.reports_dir / f"filters-{stamp}.xml"
    
    xml_content = build_filters_xml(config)
    xml_path.write_text(xml_content, encoding="utf-8")
    
    return f"Filtros gerados com sucesso e prontos para importacao no Gmail!\n- {xml_path}"


def run_apply_filters(replace_existing: bool) -> str:
    from .filters import apply_filters

    config = load_config()
    gmail_service = build_gmail_service(config)
    result = apply_filters(gmail_service, config=config, replace_existing=replace_existing)

    stamp = utc_stamp()
    json_path = config.reports_dir / f"apply-filters-{stamp}.json"
    md_path = config.reports_dir / f"apply-filters-{stamp}.md"
    write_json(json_path, result)
    write_markdown(md_path, _render_apply_filters_result(result))
    return f"Relatorios gerados:\n- {json_path}\n- {md_path}"


def _render_apply_filters_result(result: dict) -> str:
    summary = result.get("summary", {})
    failed = result.get("failed", [])
    lines = [
        "# Aplicacao de Filtros",
        "",
        f"- Filtros antigos excluidos: {summary.get('deleted_existing', 0)}",
        f"- Filtros criados: {summary.get('created', 0)}",
        f"- Falhas: {summary.get('failed', 0)}",
        f"- Filtros novos revertidos apos falha: {summary.get('rolled_back', 0)}",
        "",
        "## Falhas",
        "",
    ]
    if failed:
        for item in failed:
            lines.append(f"- `{item.get('label')}` {item.get('criteria')} -> {item.get('error')}")
    else:
        lines.append("- Nenhuma falha.")
    return "\n".join(lines) + "\n"
