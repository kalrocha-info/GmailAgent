# Python Agent Setup

Esta e a implementacao oficial do GmailAgent. O antigo prototipo em Google Apps Script foi descontinuado para manter uma unica fonte de regras e automacao.

## Objetivo desta entrega

- autenticar via Google OAuth
- ler Gmail e contatos sem alterar nada
- inventariar labels, filtros, mensagens e contatos
- gerar relatorios locais para decidir a nova estrutura
- reclassificar mensagens em lotes controlados
- conduzir a migracao legada em modo autopilot

## Arquivos principais

- [pyproject.toml](/D:/AGENTES-IA/pyproject.toml)
- [python/gmail_agent/cli.py](/D:/AGENTES-IA/python/gmail_agent/cli.py)
- [python/gmail_agent/inventory.py](/D:/AGENTES-IA/python/gmail_agent/inventory.py)

## Preparacao

1. Crie um ambiente virtual Python 3.11+
2. Instale o projeto:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
```

3. No Google Cloud:
   - crie ou reuse um projeto
   - habilite `Gmail API`
   - habilite `People API`
   - crie credenciais `OAuth Client ID` para aplicativo desktop
   - baixe o arquivo JSON e salve na raiz do projeto como `credentials.json`

## Primeiro uso

Rode:

```powershell
gmail-agent analyze --max-messages 300
```

Na primeira vez, o navegador vai abrir para voce autorizar a conta Google.

## Comandos principais

Inventario inicial:

```powershell
gmail-agent analyze --max-messages 300
```

Plano automatico:

```powershell
gmail-agent autopilot-plan
```

Execucao automatica em ciclos:

```powershell
gmail-agent autopilot-run --cycles 3 --batch-per-label 300
```

Relatorio consolidado do piloto:

```powershell
gmail-agent autopilot-report
```

Limpeza de labels vazias:

```powershell
gmail-agent cleanup-labels --limit 50
```

Manutencao continua de emails novos:

```powershell
gmail-agent maintain-recent --limit 300 --recent-days 7 --learning-days 14
```

Esse comando:
- revisa emails recentes
- aplica etiquetas atuais (`01_PROFI/*`, `02_FINANCEIRO/*`, `03_URGENTE`, `04_NOTIFICACOES`, `05_COMPRAS`, `06_NEWSLETTER`, `07_PUBLICIDADE-PROMOCOES`) nos que ainda nao estiverem organizados
- aprende quando voce **remove a etiqueta aplicada pelo agente** e **aplica outra etiqueta oficial** na mesma mensagem (janela de 14 dias)
- protege mensagens corrigidas manualmente para nao desfazer sua decisao
- salva decisoes, correcoes e regras aprendidas em `state/learned-rules.json`

## Saidas

Os relatorios sao gerados em `reports/`:

- `analysis-*.json`
- `analysis-*.md`
- `autopilot-plan-*.json`
- `autopilot-plan-*.md`
- `autopilot-run-*.json`
- `autopilot-run-*.md`
- `autopilot-report-*.json`
- `autopilot-report-*.md`
- `reports/autopilot-state.json`
- `maintain-recent-*.json`
- `maintain-recent-*.md`
- `state/learned-rules.json`

## Seguranca

- `credentials.json` e `token.json` estao no `.gitignore`
- a migracao continua em lotes controlados e com relatorios locais
- labels de sistema do Gmail nao devem ser removidas pelo fluxo
- a limpeza final de labels legadas deve acontecer apenas depois do relatorio confirmar que ficaram vazias

## Agendamento no Windows

Para rodar a cada 60 minutos, use o Agendador de Tarefas do Windows apontando para:

```powershell
gmail-agent maintain-recent --limit 300 --recent-days 7 --learning-days 14
```

Se preferir, eu posso te passar depois o comando `schtasks` pronto para criar essa tarefa automaticamente.
