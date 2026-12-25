# Relatório de Estado — GmailAgent

**Data da análise:** 2026-12-25
**Pasta local:** `D:\AGENTES-IA`
**Repositório GitHub:** [kalrocha-info/GmailAgent](https://github.com/kalrocha-info/GmailAgent)

---

## 1. Resumo Executivo

- **Sincronização local × GitHub:** ambos estão no commit `76a2283` (`main...origin/main`, *Retire legacy Apps Script implementation*). Há **1 alteração local não commitada** em [`run-maintain-recent.ps1`](run-maintain-recent.ps1).
- **Funcionamento atual:** o projeto está **operacional**. A última execução (`2026-12-24 18:57:15`) concluiu com `exit_code: 0`, e os **13/13 testes unitários** passam via `unittest`.
- **Principais riscos identificados:**
  - Bugs reais de classificação observados no último relatório (alertas de segurança do Google em português rebaixados de `03_URGENTE` para `04_NOTIFICACOES` e arquivados; vagas e promoções marcadas como `02_FINANCEIRO/EM_ATRASO` e arquivadas).
  - Módulo de aprendizado contínuo **inativo na prática** (`0` regras geradas em 418 mensagens).
  - Crescimento sem rotação/retenção de `state/maintain-recent.log` e `reports/` (~327 MB somados).
  - Inconsistências operacionais entre scripts PowerShell (`run-maintain-recent.ps1` e `repair-agent.ps1`) e no `health-check`.

---

## 2. Estado do Repositório GitHub

| Atributo | Estado |
| --- | --- |
| Repositório | `kalrocha-info/GmailAgent` |
| Visibilidade | **Público** (`isArchived: false`) |
| Branch padrão | `main` (única branch local e remota) |
| Último commit / push | `76a2283` em `2026-07-10T12:36:07Z` (*Retire legacy Apps Script implementation*) |
| Atividade | 0 stars · 0 forks · 0 issues · 0 PRs · 0 releases |
| CI / GitHub Actions | Nenhum workflow configurado |
| Licença | Sem arquivo `LICENSE` |
| Segredos no Git | `credentials.json`, `token.json`, `reports/` e `state/` estão no [`.gitignore`](.gitignore) e **não estão rastreados** |

---

## 3. Estado da Pasta Local (`D:\AGENTES-IA`)

### Git e alterações pendentes

- Branch atual: `main` sincronizada com `origin/main` (`76a2283`).
- Único arquivo modificado localmente: [`run-maintain-recent.ps1`](run-maintain-recent.ps1#L12-L19), alterado em `2026-12-19 07:18` para priorizar `.venv\Scripts\python.exe` e incluir `C:\Python314\python.exe`.
  - Motivo comprovado nos logs: em `2026-12-19 06:59–07:00`, as execuções falharam com `did not find executable at 'C:\Python313\python.exe'`.
- Sem tags e sem stash.

### Ambiente Python

- `.venv` recriado em `2026-12-19` com **Python 3.14.11**.
- Pacote `gmail-agent==0.1.0` instalado em modo editável.
- Principais dependências instaladas: `google-api-python-client==2.204.1`, `google-auth==2.63.7`, `google-auth-oauthlib==1.6.0`.
- `pytest` **não está instalado** no `.venv` nem declarado em [`pyproject.toml`](pyproject.toml) (embora exista o diretório `.pytest_cache/`).

### Pastas órfãs e uso de disco

- Pastas vazias remanescentes: `src/` (após remoção de `src/AgentAppScript.js` no commit `76a2283`) e `.tmp_doc_render/`.
- `reports/`: **4.438 arquivos (200,97 MB)**
  - `maintain`: 4.288
  - `reclassify`: 108
  - `analysis`: 18
  - `apply`: 10
  - `migrate`: 6
  - `autopilot`: 3
  - `filters`: 3
  - `cleanup`: 2
- `state/`: **21 arquivos (126,25 MB)** — quase todo o volume está em `state/maintain-recent.log` (132.378.557 bytes).

### Histórico de execuções (`state/maintain-recent.log`)

- Período coberto: `2026-03-30 15:55:22` a `2026-12-24 18:57:15`.
- Execuções iniciadas por mês:
  - `2026-04`: 754
  - `2026-05`: 764
  - `2026-06`: 619
  - `2026-07`: 259
  - `2026-12`: 6
- Hiato de ~5 meses entre `2026-07-17` e `2026-12-19`.
- Códigos de saída registrados: `0` (2.115×), `1` (114×), `103` (61×), vazio (50×), `1073807364` (1×).
- Principais ocorrências de erro/skip no log:
  - `invalid_grant`: 611 menções no texto
  - Erros Python (`[ERROR]`): 89
  - Erro de acesso concorrente ao arquivo de log: 47×
  - `Skipped` por lock ativo: 44×
  - `Python nao encontrado`: 19×
- Último heartbeat (`state/maintain-recent-heartbeat.json`): `status: "completed"`, `exit_code: 0`, `timestamp: "2026-12-24T18:57:15"`.
- **Nota:** não foi possível confirmar o estado atual da tarefa agendada `GmailAgent Maintain` (`schtasks` retornou `Endereço de rede inválido` durante a inspeção).

### Últimos 5 relatórios `maintain-recent`

| Arquivo | Alteradas | Ignoradas | Examinadas | Labels manuais aprendidas | Regras de remetente | Arquivadas |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `maintain-recent-20260717-181350.json` | 2 | 298 | 300 | 0 | 0 | 0 |
| `maintain-recent-20260717-184351.json` | 0 | 300 | 300 | 0 | 0 | 0 |
| `maintain-recent-20260717-191358.json` | 0 | 300 | 300 | 0 | 0 | 0 |
| `maintain-recent-20261224-194026.json` | 232 | 68 | 300 | 0 | 0 | 0 |
| `maintain-recent-20261224-215715.json` | 22 | 278 | 300 | 0 | 0 | 0 |

---

## 4. Estrutura do Código e Testes

### Tamanho dos módulos (`python/gmail_agent/`)

| Arquivo | Linhas |
| --- | ---: |
| `migration.py` | 1.109 |
| `commands.py` | 936 |
| `inventory.py` | 582 |
| `autopilot.py` | 346 |
| `filters.py` | 314 |
| `cli.py` | 295 |
| `learning.py` | 154 |
| `cleanup.py` | 119 |
| `auth.py` | 109 |
| `config.py` | 35 |
| `google_clients.py` | 29 |
| `reporting.py` | 22 |
| `__main__.py` | 5 |
| `__init__.py` | 1 |

### Suíte de testes (`unittest`)

Executada com `.venv\Scripts\python.exe -m unittest discover -s python\gmail_agent\tests -v`:

- **Resultado:** `Ran 13 tests in 0.011s — OK`
  - `test_archive_policy.py`: 5 testes OK
  - `test_filter_safety.py`: 2 testes OK
  - `test_learning_policy.py`: 3 testes OK
  - `test_migration_rules.py`: 3 testes OK

---

## 5. Problemas e Bugs Identificados

### P0 — Classificação e Segurança

#### 1. Alertas de segurança do Google em português rebaixados de `03_URGENTE` para `04_NOTIFICACOES`

- **Evidência (`maintain-recent-20261224-215715.json`):** dois e-mails `"Alerta de segurança"` de `Google <no-reply@accounts.google.com>` tiveram `03_URGENTE` removida e receberam `04_NOTIFICACOES` (categoria que está em `ARCHIVE_TARGET_LABELS`).
- **Causa raiz:** `is_security_urgent()` em [`python/gmail_agent/migration.py`](python/gmail_agent/migration.py#L1043-L1051) verifica `"security alert"` em inglês, mas **não** inclui `"alerta de segurança"` / `"alerta de seguranca"` em português. Por isso, a regra de remetente `"google.com": "04_NOTIFICACOES"` ([linha 121](python/gmail_agent/migration.py#L121)) é aplicada antes da checagem de `URGENT_TERMS` ([linha 550](python/gmail_agent/migration.py#L550)).

#### 2. Falsos positivos graves em `02_FINANCEIRO/EM_ATRASO` (com arquivamento automático)

- **Evidência (`maintain-recent-20261224-215715.json`):** mensagens classificadas indevidamente como `02_FINANCEIRO/EM_ATRASO`:
  - `Indeed` (`donotreply@jobalert.indeed.com`) — *"home office: ANALISTA DE DADOS JÚNIOR (200DEV) em Jobbol"*
  - `DIO` (`ead@dio.me`) — *"Carlos, analise mais vagas em tech e IA com os 10.000 créditos da sua bolsa de estudo"*
  - `Doutor Finanças` (`newsletter@doutorfinancas.pt`) — *"O que muda na sua carteira em janeiro?"*
  - `Microsoft Store` (`Microsoftstore@microsoftstore.microsoft.com`) — *"Economize 30% em planos selecionados do Microsoft 365, por tempo limitado"*
- Além disso, uma promoção do `Spotify` (*"Aproveite 2 meses de Premium por R$ 11,95."*) foi classificada como `02_FINANCEIRO/CONTAS`.
- **Causa raiz:** `is_debt_or_credit_restriction()` é executada em [`python/gmail_agent/migration.py`](python/gmail_agent/migration.py#L535-L536) **antes** de `sender_based_target()` e `is_job_blast()`, utilizando termos amplos demais em `DEBT_TERMS` ([linhas 870–985](python/gmail_agent/migration.py#L870-L985)), como `"score"`, `"atraso"`, `"negociar"`, `"negociação"`, `"regularize"` e `"cobrança"`. Como `02_FINANCEIRO/EM_ATRASO` faz parte de `ARCHIVE_TARGET_LABELS` (comportamento validado em [`test_archive_policy.py`](python/gmail_agent/tests/test_archive_policy.py#L30-L31)), esses falsos positivos são arquivados da inbox.

### P1 — Funcionalidade e Operação

#### 3. Aprendizado contínuo inativo (`0` regras geradas)

- **Evidência (`state/learned-rules.json`):** `messages_considered: 418`, `messages_with_manual_agent_label: 0`, `sender_rules: 0`, `domain_rules: 0`. O mesmo `0` se repete nos últimos 5 relatórios.
- **Causa raiz:** `_extract_learning_target()` em [`python/gmail_agent/learning.py`](python/gmail_agent/learning.py#L110-L125) ignora qualquer label em `TARGET_LABELS` e considera apenas labels legadas (`AGENTE/*`, etc.).
- **Documentação desatualizada:** [`README.md`](README.md#L61-L69), [`docs/PythonAgentSetup.md`](docs/PythonAgentSetup.md#L80-L90) e [`python/gmail_agent/cli.py`](python/gmail_agent/cli.py#L174) ainda referenciam labels `AGENTE/...`.

#### 4. Inconsistências nos scripts PowerShell e no `health-check`

- [`repair-agent.ps1`](repair-agent.ps1#L11-L17) ainda lista `C:\Python313\python.exe` como primeira opção e `.venv\Scripts\python.exe` por último (não foi atualizado junto com `run-maintain-recent.ps1`).
- Em [`run-maintain-recent.ps1`](run-maintain-recent.ps1#L20-L21):
  - `$timeoutSeconds = 1500` está declarado, mas **nunca é aplicado** (`Start-Process ... -Wait` não usa timeout).
  - `--recent-days 60` diverge do `--recent-days 7` recomendado na documentação.
- [`run-maintain-recent.ps1`](run-maintain-recent.ps1#L147) define `GMAIL_AGENT_INTERACTIVE_REAUTH = "1"` mesmo para execuções agendadas/ocultas, podendo travar esperando reautenticação interativa no navegador.
- `run_health_check()` em [`python/gmail_agent/commands.py`](python/gmail_agent/commands.py#L32-L52) captura exceções e retorna uma string, e [`python/gmail_agent/cli.py`](python/gmail_agent/cli.py#L206-L209) **sempre retorna exit code `0`** — levando `repair-agent.ps1` a reportar sucesso mesmo quando o health check falha.

### P2 — Performance, Higiene e Governança

#### 5. Redundância de chamadas à API no `maintain-recent`

- A execução de `2026-12-24 18:51` levou **5 min 27 s** (`18:51:48` → `18:57:15`).
- [`run_maintain_recent()`](python/gmail_agent/commands.py#L357-L440) chama `analyze_workspace()` até **4 vezes** na mesma execução (aprendizado 14d, inbox 60d, mensagens recentes 60d e stale inbox 60d), recarregando labels e mensagens sobrepostas.

#### 6. Crescimento ilimitado de disco

- Não há rotação para `state/maintain-recent.log` (126,25 MB) nem política de retenção para `reports/` (200,97 MB / 4.438 arquivos).

#### 7. Governança e qualidade do repositório público

- Sem workflow de CI no GitHub Actions para executar os testes automaticamente.
- Sem arquivo `LICENSE`.
- Commits recentes com autor genérico (`AI Assistant <ai@example.com>`).
- Caminhos pessoais (`C:\Users\kalro\...`) presentes nos scripts PowerShell em repositório público.

---

## 6. Plano de Ação Recomendado

1. **Corrigir classificação crítica (P0)** em [`python/gmail_agent/migration.py`](python/gmail_agent/migration.py):
   - Incluir termos de segurança em português em `is_security_urgent()` (`"alerta de segurança"`, `"alerta de seguranca"`, `"senha alterada"`, etc.).
   - Restringir `DEBT_TERMS` a expressões inequívocas de dívida/atraso (removendo palavras soltas como `"score"`, `"negociar"`, `"cobrança"`).
   - Ajustar a precedência para impedir que termos ambíguos sobreponham remetentes/vagas explícitos.
   - Adicionar testes de regressão cobrindo os casos reais de `2026-12-24`.
2. **Endurecer operação e scripts (P1):**
   - Fazer `health-check` retornar exit code `1` em caso de falha.
   - Sincronizar [`repair-agent.ps1`](repair-agent.ps1) com [`run-maintain-recent.ps1`](run-maintain-recent.ps1).
   - Aplicar o timeout real `$timeoutSeconds` no runner e desativar `GMAIL_AGENT_INTERACTIVE_REAUTH` em execuções não interativas.
   - Revisar, commitar e dar push das alterações locais.
3. **Reativar aprendizado manual e atualizar documentação (P1):**
   - Definir uma convenção explícita de feedback manual em [`python/gmail_agent/learning.py`](python/gmail_agent/learning.py) que funcione após o fim da migração de `AGENTE/*`.
   - Atualizar `README.md`, `docs/PythonAgentSetup.md` e textos de ajuda em `cli.py`.
4. **Higiene, performance e CI (P2):**
   - Implementar rotação de `state/maintain-recent.log` e retenção de `reports/`.
   - Remover pastas vazias `src/` e `.tmp_doc_render/`.
   - Reaproveitar labels e mensagens entre as etapas de `run_maintain_recent()`.
   - Adicionar workflow de CI no GitHub Actions (`python -m unittest discover`) e definir `LICENSE`.
