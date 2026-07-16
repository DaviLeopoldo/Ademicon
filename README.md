# Ademicon — Portal de Gestão de Cartas de Consórcio

Aplicação pessoal (local) para consultar suas cartas de consórcio no portal
da Ademicon, guardar histórico de assembleias e ajudar a planejar lances com
o menor custo financeiro possível.

**Status atual: Etapa 1 — investigação do portal.** Ainda não há coletor,
banco de dados ou dashboard funcionando — isso depende de entendermos o
fluxo real de login e as chamadas que o portal usa, que é o que o script
abaixo ajuda a descobrir.

## Por que rodar isso localmente, na sua máquina

Este projeto envolve seu usuário/senha do portal da Ademicon e seus dados
financeiros (saldo devedor, valores de carta, etc). Por segurança:

- Nunca coloque usuário/senha no código-fonte.
- Use um arquivo `.env` (veja `.env.example`), que já está no `.gitignore`.
- Rode o coletor e o dashboard na sua própria máquina — não em ambientes de
  nuvem compartilhados/efêmeros.

## Etapa 1 — investigar o portal (você roda isso agora)

O script `scripts/investigate_portal.py` abre uma janela real do Chromium
via Playwright. Ele **não pede sua senha em nenhum momento** — você faz
login manualmente na janela que abre, e o script só observa o tráfego de
rede (chamadas de API/JSON) enquanto você navega.

### Passo a passo

```bash
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
python scripts/investigate_portal.py
```

O script vai:

1. Abrir o Chromium numa janela visível.
2. Pedir para você navegar até a tela de login e entrar com seu usuário e
   senha manualmente.
3. Pedir, um de cada vez, para você visitar: a home/dashboard depois do
   login, a lista de cartas, o detalhe/extrato de uma carta, e o histórico
   de assembleias do grupo. A cada etapa, volte ao terminal e aperte ENTER
   para avançar.
4. Ao final, gerar em `data/raw/investigacao_<timestamp>/`:
   - `session.har` — HAR completo da sessão (**não commitar, não
     compartilhar** — pode conter cookies/tokens; já está no `.gitignore`).
   - `report.md` e `report.redacted.json` — resumo dos endpoints
     observados por etapa, com tentativa de mascarar campos sensíveis
     (senha, token, cpf, etc).

**Antes de me enviar `report.md`**, dê uma conferida rápida — a máscara de
campos sensíveis é feita por regex simples (best-effort), não é uma
garantia. Se aparecer algo que não devia (token, valor de cartão, cpf),
apague a linha antes de compartilhar.

Com esse relatório eu confirmo se dá para consumir uma API interna
diretamente (ideal) ou se vamos precisar de scraping de HTML / automação de
navegador logada (Playwright) para os módulos seguintes.

## Roadmap (próximas etapas, após a investigação)

1. **Coletor** — login automatizado (usando `.env`) + extração de dados,
   com tratamento de erro (senha incorreta, sessão expirada, bloqueio).
2. **Armazenamento** — schema SQLite (`cartas`, `assembleias`,
   `lances_historicos`) para permitir série temporal ao longo do tempo.
3. **Analisador de lances** — estatísticas do histórico de cada grupo
   (percentual médio/mediano/mín/máx de lance vencedor), custo financeiro
   real de cada estratégia (livre/embutido/misto) considerando custo de
   oportunidade, e uma recomendação de faixa de lance por carta.
4. **Dashboard** — lista de cartas + recomendações, com gráfico de evolução
   dos lances vencedores por grupo. Deixando claro que são estimativas
   históricas, não previsões garantidas.

## Estrutura do projeto

```
scripts/investigate_portal.py   # Etapa 1: investigação manual do portal
data/                            # dados locais (gitignored: raw/, *.har, *.db)
docs/                            # relatórios e notas de investigação
.env.example                     # modelo de configuração (copiar para .env)
requirements.txt
```
