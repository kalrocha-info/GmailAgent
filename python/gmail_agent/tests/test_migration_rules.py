from __future__ import annotations

import unittest

from gmail_agent.migration import infer_target_from_message, plan_message_reclassification


class MigrationRuleTests(unittest.TestCase):
    def test_indeed_job_overrides_wrong_financial_label(self) -> None:
        message = {
            "id": "m1",
            "threadId": "t1",
            "from": "Indeed <alert@indeed.com>",
            "subject": "Brivia esta contratando para Atendimento Publicitario",
            "snippet": "Oportunidades para voce nas empresas",
            "body_text": "Candidate-se para vagas nas empresas",
            "labelIds": ["finance_debt"],
        }
        label_lookup = {"finance_debt": "02_FINANCEIRO/EM_ATRASO"}

        plan = plan_message_reclassification(message, label_lookup)

        self.assertEqual(plan["target_label"], "01_PROFI/VAGAS")
        self.assertIn("02_FINANCEIRO/EM_ATRASO", plan["remove_labels"])

    def test_commercial_promotion_uses_publicidade_promocoes(self) -> None:
        message = {
            "from": "Banco <ofertas@example.com>",
            "subject": "Aproveite seu cartao sem anuidade",
            "snippet": "Cashback e limite especial por tempo limitado",
            "body_text": "Oferta exclusiva com vantagens comerciais para voce.",
        }

        self.assertEqual(infer_target_from_message(message, []), "07_PUBLICIDADE-PROMOCOES")

    def test_old_profissional_label_maps_to_new_profi_label(self) -> None:
        message = {
            "id": "m2",
            "threadId": "t2",
            "from": "Jobs <jobs@example.com>",
            "subject": "Nova vaga",
            "snippet": "Oportunidade aberta",
            "labelIds": ["old_jobs"],
        }
        label_lookup = {"old_jobs": "01_PROFISSIONAL/VAGAS"}

        plan = plan_message_reclassification(message, label_lookup)

        self.assertEqual(plan["target_label"], "01_PROFI/VAGAS")
        self.assertIn("01_PROFISSIONAL/VAGAS", plan["remove_labels"])

    def test_indeed_jobbol_with_ambiguous_terms_is_vagas(self) -> None:
        message = {
            "id": "r1",
            "threadId": "t_r1",
            "from": "Indeed <donotreply@jobalert.indeed.com>",
            "subject": "home office: ANALISTA DE DADOS JÚNIOR (200DEV) em Jobbol",
            "snippet": "Perfil com score de aderência e capacidade de negociar prazos sem atraso.",
            "labelIds": ["em_atraso", "newsletter", "notif"],
        }
        label_lookup = {
            "em_atraso": "02_FINANCEIRO/EM_ATRASO",
            "newsletter": "06_NEWSLETTER",
            "notif": "04_NOTIFICACOES",
        }

        plan = plan_message_reclassification(message, label_lookup)

        self.assertEqual(plan["target_label"], "01_PROFI/VAGAS")
        self.assertIn("02_FINANCEIRO/EM_ATRASO", plan["remove_labels"])

    def test_dio_bolsa_estudo_is_learning(self) -> None:
        message = {
            "id": "r2",
            "threadId": "t_r2",
            "from": '"Iglá da DIO" <ead@dio.me>',
            "subject": "Carlos, analise mais vagas em tech e IA com os 10.000 créditos da sua bolsa de estudo",
            "snippet": "Regularize sua inscrição e confira o score das vagas recomendadas.",
            "labelIds": ["em_atraso", "newsletter"],
        }
        label_lookup = {
            "em_atraso": "02_FINANCEIRO/EM_ATRASO",
            "newsletter": "06_NEWSLETTER",
        }

        plan = plan_message_reclassification(message, label_lookup)

        self.assertEqual(plan["target_label"], "08_LEARNING")
        self.assertIn("02_FINANCEIRO/EM_ATRASO", plan["remove_labels"])

    def test_doutor_financas_newsletter_is_newsletter(self) -> None:
        message = {
            "id": "r3",
            "threadId": "t_r3",
            "from": '"Doutor Finanças" <newsletter@doutorfinancas.pt>',
            "subject": "O que muda na sua carteira em janeiro? 🎄",
            "snippet": "Dicas para negociar condições e evitar atraso em contas do mês.",
            "labelIds": ["em_atraso", "newsletter", "notif"],
        }
        label_lookup = {
            "em_atraso": "02_FINANCEIRO/EM_ATRASO",
            "newsletter": "06_NEWSLETTER",
            "notif": "04_NOTIFICACOES",
        }

        plan = plan_message_reclassification(message, label_lookup)

        self.assertEqual(plan["target_label"], "06_NEWSLETTER")
        self.assertIn("02_FINANCEIRO/EM_ATRASO", plan["remove_labels"])

    def test_microsoft_store_365_offer_is_newsletter(self) -> None:
        message = {
            "id": "r4",
            "threadId": "t_r4",
            "from": "Microsoft Store <Microsoftstore@microsoftstore.microsoft.com>",
            "subject": "Economize 30% em planos selecionados do Microsoft 365, por tempo limitado",
            "snippet": "Cobrança recorrente após o período promocional.",
            "labelIds": ["em_atraso", "newsletter"],
        }
        label_lookup = {
            "em_atraso": "02_FINANCEIRO/EM_ATRASO",
            "newsletter": "06_NEWSLETTER",
        }

        plan = plan_message_reclassification(message, label_lookup)

        self.assertEqual(plan["target_label"], "06_NEWSLETTER")
        self.assertIn("02_FINANCEIRO/EM_ATRASO", plan["remove_labels"])

    def test_spotify_premium_promo_is_newsletter(self) -> None:
        message = {
            "id": "r5",
            "threadId": "t_r5",
            "from": "Spotify <no-reply@spotify.com>",
            "subject": "Você é quem manda.  Aproveite 2 meses de Premium por R$ 11,95.",
            "snippet": "Oferta por tempo limitado; cobrança mensal após o período.",
            "labelIds": ["contas", "newsletter", "notif"],
        }
        label_lookup = {
            "contas": "02_FINANCEIRO/CONTAS",
            "newsletter": "06_NEWSLETTER",
            "notif": "04_NOTIFICACOES",
        }

        plan = plan_message_reclassification(message, label_lookup)

        self.assertEqual(plan["target_label"], "06_NEWSLETTER")
        self.assertIn("02_FINANCEIRO/CONTAS", plan["remove_labels"])

    def test_omniagentic_challenges_are_newsletter(self) -> None:
        for subject in (
            'Hobbies & Games - "Build Gaming Challenges for OmniAgentic 🎮"',
            "Create Business Challenges for OmniAgentic 💼",
        ):
            message = {
                "id": "r6",
                "threadId": "t_r6",
                "from": "Alignerr <working@alignerr.com>",
                "subject": subject,
                "snippet": "Check out the latest challenge series.",
                "labelIds": ["notif"],
            }
            label_lookup = {"notif": "04_NOTIFICACOES"}

            plan = plan_message_reclassification(message, label_lookup)

            self.assertEqual(plan["target_label"], "06_NEWSLETTER")
            self.assertNotEqual(plan["target_label"], "01_PROFI/PROJETOS-PJ")

    def test_google_security_alert_in_portuguese_stays_urgent(self) -> None:
        for subject in (
            "Alerta de segurança",
            "Alerta de segurança para exemplo@gmail.com",
        ):
            message = {
                "id": "r7",
                "threadId": "t_r7",
                "from": "Google <no-reply@accounts.google.com>",
                "subject": subject,
                "snippet": "Atividade suspeita ou novo login detectado na sua conta.",
                "labelIds": ["urgente"],
            }
            label_lookup = {"urgente": "03_URGENTE"}

            plan = plan_message_reclassification(message, label_lookup)

            self.assertEqual(plan["target_label"], "03_URGENTE")
            self.assertNotIn("03_URGENTE", plan["remove_labels"])

    def test_real_overdue_bank_notice_still_maps_to_em_atraso(self) -> None:
        message = {
            "from": "Banco <atendimento@itau.com.br>",
            "subject": "Aviso: fatura em atraso",
            "snippet": "Ainda não recebemos o pagamento da sua fatura.",
        }

        self.assertEqual(infer_target_from_message(message, []), "02_FINANCEIRO/EM_ATRASO")

    # --- Regressões do dry-run de 25/12/2026: Secção 1 (EM_ATRASO) ---

    def test_openrouter_score_newsletter_not_em_atraso(self) -> None:
        message = {
            "from": "OpenRouter Team <welcome@openrouter.ai>",
            "subject": "How models score before you switch",
            "snippet": "Compare model benchmarks and latency.",
        }
        legacy_filter = [{"id": "f1", "criteria": {"query": "score"}, "target_label": "02_FINANCEIRO/EM_ATRASO", "specificity": 1}]
        self.assertEqual(infer_target_from_message(message, [], filter_rules=legacy_filter), "06_NEWSLETTER")

    def test_openai_plan_not_renewed_is_notifications(self) -> None:
        message = {
            "from": "OpenAI <noreply@tm.openai.com>",
            "subject": "ChatGPT: seu plano não será renovado",
            "snippet": "Seu plano não terá renovação automática.",
        }
        legacy_filter = [{"id": "f2", "criteria": {"query": "plano"}, "target_label": "02_FINANCEIRO/EM_ATRASO", "specificity": 1}]
        self.assertEqual(infer_target_from_message(message, [], filter_rules=legacy_filter), "04_NOTIFICACOES")

    def test_openai_new_signin_stays_urgent(self) -> None:
        message = {
            "from": "OpenAI <noreply@tm.openai.com>",
            "subject": "New sign-in to your OpenAI account",
            "snippet": "A new login was detected.",
        }
        self.assertEqual(infer_target_from_message(message, []), "03_URGENTE")

    def test_nubank_marketing_limpe_seu_nome_is_promo(self) -> None:
        message = {
            "from": "Nubank <todomundo@nubank.com.br>",
            "subject": "Limpe seu nome",
            "snippet": "Confira opções especiais para você.",
        }
        self.assertEqual(infer_target_from_message(message, []), "07_PUBLICIDADE-PROMOCOES")

    def test_nubank_marketing_descontos_is_promo(self) -> None:
        message = {
            "from": "Nubank <todomundo@nubank.com.br>",
            "subject": "Conheça os descontos que temos pra você!",
            "snippet": "Descontos exclusivos em parceiros.",
        }
        self.assertEqual(infer_target_from_message(message, []), "07_PUBLICIDADE-PROMOCOES")

    def test_nubank_marketing_dividas_is_promo(self) -> None:
        message = {
            "from": "Nubank <todomundo@nubank.com.br>",
            "subject": "Comece o ano novo sem dívidas em aberto",
            "snippet": "Organize sua vida financeira em 2027.",
        }
        self.assertEqual(infer_target_from_message(message, []), "07_PUBLICIDADE-PROMOCOES")

    # --- Regressões do dry-run de 25/12/2026: Secção 2 (VAGAS / 08_LEARNING) ---

    def test_dio_marketing_and_courses_are_learning(self) -> None:
        subjects = [
            "Carlos, desbloqueie o seu presente de Natal: acesso total à DIO no PIX parcelado",
            "Carlos, escolha como se preparar para a sua primeira vaga em tech",
            "Carlos, comece a carreira em tech já preparado para as vagas internacionais",
        ]
        for subject in subjects:
            message = {
                "from": '"Iglá da DIO" <ead@dio.me>',
                "subject": subject,
                "snippet": "Prepare-se para vagas em tecnologia com nossa formação.",
            }
            self.assertEqual(infer_target_from_message(message, []), "08_LEARNING")

    def test_scrimba_live_events_is_learning(self) -> None:
        message = {
            "from": "Per from Scrimba <per@scrimba.com>",
            "subject": "📅 Live events to help you become a better developer",
            "snippet": "Join our live coding sessions and career tips.",
        }
        self.assertEqual(infer_target_from_message(message, []), "08_LEARNING")

    def test_ted_recommendations_is_newsletter(self) -> None:
        message = {
            "from": "TED Recommends <recommendations@ted.com>",
            "subject": "Carlos, your recommendation for November 30, 2021 is...",
            "snippet": "New talks about opportunities and future work.",
        }
        self.assertEqual(infer_target_from_message(message, []), "06_NEWSLETTER")

    def test_doutores_do_excel_ai_course_is_learning(self) -> None:
        message = {
            "from": "Daniel Delgado <news@news.doutoresdoexcel.com.br>",
            "subject": "4 soluções com IA que você vai aprender a construir. Sem pagar nada.",
            "snippet": "Aulas práticas para acelerar sua carreira.",
        }
        self.assertEqual(infer_target_from_message(message, []), "08_LEARNING")

    def test_reclameaqui_mail2_is_newsletter(self) -> None:
        message = {
            "from": "Reclame AQUI <automatico@mail2.reclameaqui.com.br>",
            "subject": "Quer impactar na reputação da PicPay Bank? 😉",
            "snippet": "Veja oportunidades de avaliar empresas.",
        }
        self.assertEqual(infer_target_from_message(message, []), "06_NEWSLETTER")

    def test_pagoufacil_nubank_loan_promo_is_promo(self) -> None:
        message = {
            "from": "Pagou Facil <contato@pagoufacil.com.br>",
            "subject": "Confira as oportunidades do Nubank para seu empréstimo!",
            "snippet": "Condições especiais para crédito pessoal.",
        }
        self.assertEqual(infer_target_from_message(message, []), "07_PUBLICIDADE-PROMOCOES")

    def test_vaga_only_in_body_does_not_classify_as_vagas(self) -> None:
        message = {
            "from": "Revista <editor@revista.example>",
            "subject": "Resumo editorial de dezembro",
            "snippet": "Neste mês comentamos sobre uma vaga em conselho comunitário.",
        }
        self.assertNotEqual(infer_target_from_message(message, []), "01_PROFI/VAGAS")

    # --- Regressões do dry-run de 25/12/2026: Secção 3 (URGENTE) ---

    def test_aliexpress_seller_messages_is_compras(self) -> None:
        message = {
            "from": "AliExpress <notice@info.aliexpress.com>",
            "subject": "Você tem mensagens de vendedor",
            "snippet": "Faça login para responder ao vendedor.",
        }
        legacy_filter = [{"id": "f3", "criteria": {"query": "login"}, "target_label": "03_URGENTE", "specificity": 1}]
        self.assertEqual(infer_target_from_message(message, [], filter_rules=legacy_filter), "05_COMPRAS")

    def test_nvidia_cloud_welcome_is_notifications(self) -> None:
        message = {
            "from": "noreply-cloud-accounts@nvidia.com",
            "subject": "Welcome to NVIDIA Cloud Account!",
            "snippet": "Thanks for creating your account. Sign-in anytime.",
        }
        self.assertEqual(infer_target_from_message(message, []), "04_NOTIFICACOES")

    def test_outsystems_registration_is_notifications(self) -> None:
        message = {
            "from": "Nuno Vaz Antunes <innovation@outsystems.com>",
            "subject": "Thank you for registering for Partner Success - Project Neo Technical Deep Dive Update!",
            "snippet": "Your registration is confirmed.",
        }
        self.assertEqual(infer_target_from_message(message, []), "04_NOTIFICACOES")

    def test_aliexpress_product_retargeting_is_promo(self) -> None:
        message = {
            "from": "AliExpress <ae.care.a@mail.aliexpress.com>",
            "subject": "Carlos, veja novamente: Xiaomi-repetidor de wi-fi pro, versão inglesa, ...",
            "snippet": "Aproveite o preço especial.",
        }
        self.assertEqual(infer_target_from_message(message, []), "07_PUBLICIDADE-PROMOCOES")

    def test_booking_reservation_updated_is_notifications(self) -> None:
        message = {
            "from": "Booking.com <customer.service@booking.com>",
            "subject": "A sua reserva atualizada em Casa das Bonecas",
            "snippet": "A sua reserva foi atualizada com sucesso.",
        }
        self.assertEqual(infer_target_from_message(message, []), "04_NOTIFICACOES")

    def test_indeed_senior_engineer_not_urgent_even_with_security_words_in_body(self) -> None:
        message = {
            "from": "Indeed <donotreply@jobalert.indeed.com>",
            "subject": "Senior Software Engineer – AI Code Review em Sovrano AI. 1 vaga de home office em Poços de Caldas, MG",
            "snippet": "Candidate-se agora. Novo login ou código de verificação de segurança mencionado na descrição.",
        }
        self.assertEqual(infer_target_from_message(message, []), "01_PROFI/VAGAS")

    # --- Regressões do dry-run de 25/12/2026: Secção 4 (CONTAS) ---

    def test_glovo_conta_nos_is_newsletter(self) -> None:
        message = {
            "from": "Glovo <toktok@info.glovoapp.com>",
            "subject": "Conta-nos se o que pagas está de acordo com o que te oferecemos",
            "snippet": "A tua opinião ajuda-nos a melhorar.",
        }
        self.assertEqual(infer_target_from_message(message, []), "06_NEWSLETTER")

    def test_diogo_molina_recordings_are_newsletter(self) -> None:
        subjects = [
            "[Gravação Liberada] Como Ter Clientes Todos os Meses",
            "Ainda da tempo de assistir a gravação",
        ]
        for subject in subjects:
            message = {
                "from": "Diogo Molina <diogomolina@diogomolina.com.br>",
                "subject": subject,
                "snippet": "Assista antes que saia do ar.",
            }
            self.assertEqual(infer_target_from_message(message, []), "06_NEWSLETTER")

    def test_revolut_gold_card_promo_is_promo(self) -> None:
        message = {
            "from": "Revolut <no-reply@revolut.com>",
            "subject": "Obtenha o cartão com ouro real",
            "snippet": "Oferta exclusiva Revolut Bank.",
        }
        self.assertEqual(infer_target_from_message(message, []), "07_PUBLICIDADE-PROMOCOES")

    def test_universo_insurance_promo_is_promo(self) -> None:
        message = {
            "from": "Universo <noreply@universo.pt>",
            "subject": "O seu orçamento sempre protegido com o Seguro Universo por 2,99€/mês",
            "snippet": "Condições especiais de adesão.",
        }
        self.assertEqual(infer_target_from_message(message, []), "07_PUBLICIDADE-PROMOCOES")

    def test_petz_satisfaction_survey_is_notifications(self) -> None:
        message = {
            "from": '"Petz | Satisfação" <faleconosco@solucx.com.br>',
            "subject": "Carlos, queremos saber como foi sua experiência.",
            "snippet": "Responda ao nosso inquérito rápido.",
        }
        self.assertEqual(infer_target_from_message(message, []), "04_NOTIFICACOES")

    def test_conta_as_verb_does_not_classify_as_contas(self) -> None:
        message = {
            "from": "Survey <survey@example.org>",
            "subject": "Conta-nos a tua opinião",
            "snippet": "Queremos ouvir-te sobre o serviço.",
        }
        self.assertNotEqual(infer_target_from_message(message, []), "02_FINANCEIRO/CONTAS")

    def test_legacy_filter_cannot_force_em_atraso_for_non_debt_sender(self) -> None:
        message = {
            "from": "Loja <info@loja.example>",
            "subject": "Resumo da semana",
            "snippet": "Veja as novidades e o score da nossa loja.",
        }
        legacy_filter = [{"id": "f4", "criteria": {"query": "score"}, "target_label": "02_FINANCEIRO/EM_ATRASO", "specificity": 1}]
        self.assertNotEqual(infer_target_from_message(message, [], filter_rules=legacy_filter), "02_FINANCEIRO/EM_ATRASO")

    # --- Regressões do 2º dry-run (25/12/2026) ---

    def test_meta_account_recovery_code_stays_urgent(self) -> None:
        message = {
            "from": "Meta Account Security <security@account.meta.com>",
            "subject": "Usa 58173640 para recuperares o acesso à tua conta",
            "snippet": "Código único para recuperar o acesso.",
        }
        self.assertEqual(infer_target_from_message(message, []), "03_URGENTE")

    def test_nubank_access_code_stays_urgent(self) -> None:
        message = {
            "from": "Nubank <todomundo@nubank.com.br>",
            "subject": "Esse é seu código de acesso",
            "snippet": "Use o código para acessar sua conta.",
        }
        self.assertEqual(infer_target_from_message(message, []), "03_URGENTE")

    def test_spotify_login_code_stays_urgent(self) -> None:
        message = {
            "from": "Spotify <no-reply@alerts.spotify.com>",
            "subject": "681401 - Your Spotify login code",
            "snippet": "Enter this code to log in.",
        }
        self.assertEqual(infer_target_from_message(message, []), "03_URGENTE")

    def test_raia_password_changed_stays_urgent(self) -> None:
        message = {
            "from": "Raia <contato@e.drogaraia.com.br>",
            "subject": "A senha da sua conta Raia foi alterada",
            "snippet": "Se não foi você, entre em contato.",
        }
        self.assertEqual(infer_target_from_message(message, []), "03_URGENTE")

    def test_openai_passkey_added_stays_urgent(self) -> None:
        message = {
            "from": "OpenAI <noreply@tm.openai.com>",
            "subject": "A new security key or passkey was added to your account",
            "snippet": "If this wasn't you, secure your account.",
        }
        self.assertEqual(infer_target_from_message(message, []), "03_URGENTE")

    def test_temu_recent_login_check_is_urgent(self) -> None:
        message = {
            "from": "Temu <orders@order.temu.com>",
            "subject": "Carlos Rocha, você fez login recentemente na Temu?",
            "snippet": "Confirme se foi você.",
        }
        self.assertEqual(infer_target_from_message(message, []), "03_URGENTE")

    def test_outsystems_registration_with_footer_security_text_stays_notifications(self) -> None:
        message = {
            "from": "Nuno Vaz Antunes <innovation@outsystems.com>",
            "subject": "Thank you for registering for Partner Success - Project Neo Technical Deep Dive Update!",
            "snippet": "Your registration is confirmed. Need a password reset or OTP?",
        }
        self.assertEqual(infer_target_from_message(message, []), "04_NOTIFICACOES")

    def test_caixa_previdencia_debit_notice_is_contas(self) -> None:
        message = {
            "from": '"Caixa Vida e Previdência" <caixaprev@mktcloudtecnologia.caixavidaeprevidencia.com.br>',
            "subject": "Aviso de débito - Parcela do seu Seguro de Vida",
            "snippet": "Consulte o certificado da sua apólice.",
        }
        self.assertEqual(infer_target_from_message(message, []), "02_FINANCEIRO/CONTAS")

    def test_caixa_experiencia_cliente_is_not_projetos_pj(self) -> None:
        message = {
            "from": '"CAIXA Vida e Previdência" <experienciadocliente@caixavidaeprevidencia.com.br>',
            "subject": "Vamos construir juntos um futuro melhor?",
            "snippet": "Conheça nossos planos de previdência.",
        }
        self.assertEqual(infer_target_from_message(message, []), "02_FINANCEIRO/CONTAS")

    def test_at_gov_pt_iuc_payment_is_contas(self) -> None:
        message = {
            "from": '"Autoridade Tributária e Aduaneira" <info@at.gov.pt>',
            "subject": "Pagamento - IUC ABRIL/2022 – Matrícula: 43-86-ZU",
            "snippet": "Documento de pagamento disponível no Portal das Finanças.",
        }
        self.assertEqual(infer_target_from_message(message, []), "02_FINANCEIRO/CONTAS")

    def test_dominio_document_and_mercadolivre_arrival_and_brother_order(self) -> None:
        self.assertEqual(
            infer_target_from_message(
                {"from": '"Domínio Serviços Financeiros" <digitalbanking@dominio.tr.com>', "subject": "Seu documento chegou!", "snippet": ""},
                [],
            ),
            "02_FINANCEIRO/CONTAS",
        )
        self.assertEqual(
            infer_target_from_message(
                {"from": "Mercado Livre <no-reply@info.mercadolivre.com.br>", "subject": "Sua compra chegou, aproveite!", "snippet": ""},
                [],
            ),
            "05_COMPRAS",
        )
        self.assertEqual(
            infer_target_from_message(
                {"from": "Brother Portugal <web@grupofb.es>", "subject": "A sua encomenda em Brother Portugal foi recebida!", "snippet": ""},
                [],
            ),
            "05_COMPRAS",
        )

    def test_iefp_offers_are_vagas_and_zurich_metamail_comparaja_not_profi(self) -> None:
        self.assertEqual(
            infer_target_from_message(
                {"from": "<iefponline@iefp.pt>", "subject": "iefponline - Ofertas adequadas ao(s) seu(s) perfil(is)", "snippet": ""},
                [],
            ),
            "01_PROFI/VAGAS",
        )
        self.assertEqual(
            infer_target_from_message(
                {"from": "Zurich Portugal <ZurichPortugal@express.medallia.eu>", "subject": "A sua opinião conta, 2 minutos do seu tempo", "snippet": "Como cliente..."},
                [],
            ),
            "04_NOTIFICACOES",
        )
        self.assertEqual(
            infer_target_from_message(
                {"from": "WhatsApp for Business <no-reply@messaging.metamail.com>", "subject": "Seu plano de IA: da adoção ao ROI", "snippet": "Projeto para sua empresa e cliente."},
                [],
            ),
            "06_NEWSLETTER",
        )
        self.assertEqual(
            infer_target_from_message(
                {"from": '"ComparaJá.pt" <geral@comparaja.pt>', "subject": "O ano está a acabar. Já fechaste o preço da luz para 2027?", "snippet": ""},
                [],
            ),
            "06_NEWSLETTER",
        )
        self.assertEqual(
            infer_target_from_message(
                {"from": "C6 Bank <relacionamento@mail.c6bank.com.br>", "subject": "Seu salário pode valer o dobro em 2027", "snippet": "Certificado de investimento."},
                [],
            ),
            "06_NEWSLETTER",
        )
        self.assertEqual(
            infer_target_from_message(
                {"from": '"AmorSaúde" <naoresponda@amorsaude.com>', "subject": "Remarque sua consulta agora!", "snippet": ""},
                [],
            ),
            "04_NOTIFICACOES",
        )


if __name__ == "__main__":
    unittest.main()
