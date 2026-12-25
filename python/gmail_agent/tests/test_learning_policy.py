from datetime import datetime, timedelta, timezone
import unittest

from gmail_agent.learning import (
    get_protected_message_ids,
    rebuild_learning_state,
    record_agent_decisions,
)
from gmail_agent.migration import (
    apply_learning_state,
    execute_reclassification_plan,
    infer_target_from_message,
)


def _message(message_id: str, sender: str, label_id: str) -> dict:
    return {"id": message_id, "from": sender, "labelIds": [label_id]}


class LearningPolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.labels = [
            {"id": "manual_finance", "name": "AGENTE/FINANCEIRO/CONTAS"},
            {"id": "manual_jobs", "name": "AGENTE/TRABALHO/VAGAS"},
        ]

    def test_single_manual_example_does_not_create_sender_rule(self) -> None:
        report = {
            "labels": self.labels,
            "messages": [_message("1", "Banco <contato@banco.test>", "manual_finance")],
        }

        state = rebuild_learning_state(report)

        self.assertEqual(state["sender_rules"], {})

    def test_consistent_examples_create_rule_with_confidence(self) -> None:
        report = {
            "labels": self.labels,
            "messages": [
                _message("1", "Banco <contato@banco.test>", "manual_finance"),
                _message("2", "Banco <contato@banco.test>", "manual_finance"),
            ],
        }

        state = rebuild_learning_state(report)

        rule = state["sender_rules"]["contato@banco.test"]
        self.assertEqual(rule["target_label"], "02_FINANCEIRO/CONTAS")
        self.assertEqual(rule["confidence"], 1.0)

    def test_inconsistent_sender_does_not_create_rule(self) -> None:
        report = {
            "labels": self.labels,
            "messages": [
                _message("1", "Contato <multi@example.test>", "manual_finance"),
                _message("2", "Contato <multi@example.test>", "manual_finance"),
                _message("3", "Contato <multi@example.test>", "manual_jobs"),
            ],
        }

        state = rebuild_learning_state(report)

        self.assertNotIn("multi@example.test", state["sender_rules"])

    def test_manual_correction_of_agent_label_creates_sender_rule(self) -> None:
        now = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
        labels = [
            {"id": "notif", "name": "04_NOTIFICACOES"},
            {"id": "news", "name": "06_NEWSLETTER"},
        ]
        previous_state = {
            "agent_decisions": {
                "m1": {"label": "04_NOTIFICACOES", "recorded_at": now.isoformat()},
                "m2": {"label": "04_NOTIFICACOES", "recorded_at": now.isoformat()},
            },
            "manual_corrections": {},
        }
        # Utilizador removeu 04_NOTIFICACOES e aplicou 06_NEWSLETTER nas duas mensagens
        report = {
            "labels": labels,
            "messages": [
                _message("m1", "Boletim <boletim@site.test>", "news"),
                _message("m2", "Boletim <boletim@site.test>", "news"),
            ],
        }

        state = rebuild_learning_state(report, previous_state=previous_state, learning_days=14, now=now)

        self.assertEqual(state["sender_rules"]["boletim@site.test"]["target_label"], "06_NEWSLETTER")
        self.assertEqual(state["sender_rules"]["boletim@site.test"]["hits"], 2)
        self.assertEqual(state["summary"]["manual_corrections"], 2)
        self.assertEqual(get_protected_message_ids(state), {"m1", "m2"})

    def test_unchanged_agent_message_does_not_create_rule(self) -> None:
        now = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
        labels = [{"id": "notif", "name": "04_NOTIFICACOES"}]
        previous_state = {
            "agent_decisions": {
                "m1": {"label": "04_NOTIFICACOES", "recorded_at": now.isoformat()},
                "m2": {"label": "04_NOTIFICACOES", "recorded_at": now.isoformat()},
            },
            "manual_corrections": {},
        }
        report = {
            "labels": labels,
            "messages": [
                _message("m1", "Boletim <boletim@site.test>", "notif"),
                _message("m2", "Boletim <boletim@site.test>", "notif"),
            ],
        }

        state = rebuild_learning_state(report, previous_state=previous_state, learning_days=14, now=now)

        self.assertEqual(state["sender_rules"], {})
        self.assertEqual(state["manual_corrections"], {})

    def test_keeping_agent_label_with_second_label_is_not_manual_correction(self) -> None:
        now = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
        labels = [
            {"id": "notif", "name": "04_NOTIFICACOES"},
            {"id": "news", "name": "06_NEWSLETTER"},
        ]
        previous_state = {
            "agent_decisions": {
                "m1": {"label": "04_NOTIFICACOES", "recorded_at": now.isoformat()},
            },
            "manual_corrections": {},
        }
        report = {
            "labels": labels,
            "messages": [
                {"id": "m1", "from": "Boletim <boletim@site.test>", "labelIds": ["notif", "news"]},
            ],
        }

        state = rebuild_learning_state(report, previous_state=previous_state, learning_days=14, now=now)

        self.assertEqual(state["manual_corrections"], {})

    def test_learned_rule_overrides_generic_term_rules(self) -> None:
        learned = {
            "sender_rules": {
                "boletim@site.test": {
                    "target_label": "06_NEWSLETTER",
                    "hits": 2,
                    "confidence": 1.0,
                }
            },
            "domain_rules": {},
        }
        message = {
            "from": "Boletim <boletim@site.test>",
            "subject": "Resumo semanal: fatura, pix, boleto e desconto",
            "snippet": "Oferta e promocao comentadas na edicao.",
        }
        try:
            apply_learning_state(learned)
            self.assertEqual(infer_target_from_message(message, []), "06_NEWSLETTER")
        finally:
            apply_learning_state(None)

    def test_expired_manual_correction_is_pruned(self) -> None:
        now = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
        old = (now - timedelta(days=20)).isoformat()
        previous_state = {
            "agent_decisions": {},
            "manual_corrections": {
                "old_m": {
                    "target_label": "06_NEWSLETTER",
                    "previous_label": "04_NOTIFICACOES",
                    "from": "boletim@site.test",
                    "recorded_at": old,
                }
            },
        }
        state = rebuild_learning_state(
            {"labels": [], "messages": []},
            previous_state=previous_state,
            learning_days=14,
            now=now,
        )
        self.assertEqual(state["manual_corrections"], {})
        self.assertEqual(state["sender_rules"], {})

    def test_protected_message_is_skipped_by_reclassification(self) -> None:
        class _DummyGmail:
            def __init__(self) -> None:
                self.called = False

            def users(self):
                return self

            def messages(self):
                return self

            def modify(self, **kwargs):
                self.called = True
                return self

            def execute(self):
                return {}

        labels = [
            {"id": f"id_{i}", "name": name}
            for i, name in enumerate([
                "01_PROFI/TRABALHO", "01_PROFI/PROJETOS-PJ", "01_PROFI/VAGAS",
                "01_PROFI/CANDIDATURAS", "02_FINANCEIRO/CONTAS", "02_FINANCEIRO/EM_ATRASO",
                "03_URGENTE", "04_NOTIFICACOES", "05_COMPRAS", "06_NEWSLETTER",
                "07_PUBLICIDADE-PROMOCOES", "08_LEARNING",
            ])
        ]
        report = {
            "labels": labels,
            "messages": [
                {
                    "id": "m_prot",
                    "threadId": "t1",
                    "from": "Banco <contato@itau.com.br>",
                    "subject": "Aviso",
                    "snippet": "",
                    "labelIds": ["id_9"],
                }
            ],
        }
        gmail = _DummyGmail()
        result = execute_reclassification_plan(
            gmail,
            report,
            limit=10,
            protected_message_ids={"m_prot"},
        )
        self.assertFalse(gmail.called)
        self.assertEqual(result["summary"]["messages_changed"], 0)
        self.assertEqual(result["skipped"][0]["reason"], "correcao manual protegida")

    def test_record_agent_decisions_does_not_overwrite_manual_correction(self) -> None:
        state = {
            "agent_decisions": {},
            "manual_corrections": {
                "m1": {"target_label": "06_NEWSLETTER", "previous_label": "04_NOTIFICACOES", "from": "a@b.test"},
            },
        }
        record_agent_decisions(
            state,
            [
                {"message_id": "m1", "applied_target_label": "04_NOTIFICACOES"},
                {"message_id": "m2", "applied_target_label": "01_PROFI/VAGAS"},
            ],
        )
        self.assertNotIn("m1", state["agent_decisions"])
        self.assertEqual(state["agent_decisions"]["m2"]["label"], "01_PROFI/VAGAS")


if __name__ == "__main__":
    unittest.main()
