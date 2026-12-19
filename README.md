# Rastreador de Promoções

Todo dia de manhã, visita as páginas de ofertas listadas em `sites.txt`, extrai os produtos em
promoção, compara com o dia anterior e publica um site (GitHub Pages) com:

- **Novos hoje**: o que entrou em promoção, o que baixou de preço e o que saiu.
- **Todas de hoje**: filtro por loja e ordenação por desconto ou preço.
- **Público**: Todos · Adulto · Mulher · Homem · Criança (Mulher e Homem incluem itens unissex; Adulto exclui infantil). A escolha fica salva no navegador. Na Carhartt o público vem do próprio filtro de gênero da loja; nas outras, do nome e do link do produto.
- **Seletor de data** para ver os dias anteriores.

## Como funciona

```
sites.txt ──► run.py ──► tracker/collect.py ──► data/AAAA-MM-DD.json ──► tracker/site.py ──► site/
                         (Playwright)            (histórico, no git)      (index.html + JSON)
```

1. **Extração.** Para cada página, primeiro tenta os dados estruturados (JSON-LD/schema.org).
   Se não houver, usa um extrator específico da loja (`tracker/sites/`). Para arquivos de
   afiliados, lê CSV/TSV (`tracker/sites/feed.py`).
2. **Bloqueios.** Se a loja mostra verificação anti-robô, 403/429 ou página de manutenção, a fonte é
   marcada como `bloqueado` ou `indisponivel`. **O rastreador não tenta contornar bloqueios.**
3. **Comparação.** Cada produto é identificado pelo link.
   - `NOVO`: não estava em promoção na coleta anterior
   - `BAIXOU`: já estava, mas o preço caiu
   - `SAIU`: estava e não está mais
   Cada página é comparada com o último dia em que *ela* funcionou: se uma loja falhar num dia,
   seus produtos não viram "SAIU", e no dia seguinte não aparecem todos como "NOVO".
4. **Avisos.** Se uma loja bloquear, der erro (ex.: o site mudou e o extrator quebrou) ou ficar
   indisponível por 3 dias seguidos, a execução no GitHub termina com falha, e o GitHub manda
   e-mail. Os dados são salvos e o site é publicado mesmo assim.

### Lojas

| Loja | Situação | Como é lida |
|---|---|---|
| Patagonia | ⚠️ no GitHub Actions a loja responde "em manutenção" | extrator próprio; desconto **por cor**, cada produto+cor é um item (`...84684.html?dwvar_84684_color=WLWT`) |
| Arc'teryx | ✅ | extrator próprio; percorre a página toda (os cartões só são montados quando aparecem na tela) |
| Carhartt | ✅ | extrator próprio; clica em "See 24 more" até carregar tudo |
| On | ✅ | extrator próprio na página "Last Season"; clica em "Show more" até carregar tudo; cada produto+cor é um item |
| The North Face | 🚫 anti-robô (PerimeterX) | usar feed de afiliados |
| Columbia | 🚫 anti-robô (PerimeterX/Cloudflare) | usar feed de afiliados |
| New Balance | 🚫 403 do Akamai na página de ofertas | usar feed de afiliados |
| Peak Performance | 🚫 anti-robô (PerimeterX, "Press & Hold") já na página inicial | usar feed de afiliados |
| Ortovox | 🚫 403 em todas as páginas, inclusive a inicial | usar feed de afiliados |
| Lacoste | 🚫 403 do Akamai já na página inicial (lacoste.com/us) | usar feed de afiliados |
| Norrøna | 🔒 o outlet (`/us/en/products/reduced`) só mostra preços para membros logados do programa de fidelidade | sem preço público na página |

Quando a listagem mostra uma **faixa de preços** (ex.: "$900 riscado, $630 – $900"), o item é salvo
com o menor preço atual e o menor preço original, marcado como "a partir de", e o desconto aparece
como "até −30%".

## Colocar no ar (GitHub)

1. Crie um repositório no GitHub e envie esta pasta.
2. **Settings → Pages → Build and deployment → Source: GitHub Actions.**
3. **Actions → Rastreador diário → Run workflow** para a primeira coleta.
4. O site fica em `https://SEU-USUARIO.github.io/NOME-DO-REPO/`.

Roda sozinho todo dia às 07:17 (horário de Brasília). Para mudar, edite o `cron` em
`.github/workflows/daily.yml` (o horário é em UTC).

## Adicionar lojas

Edite `sites.txt`: uma página de ofertas por linha. Antes, teste:

```bash
python tools/probe.py "https://www.loja.com/sale"
```

Ele mostra se a página tem JSON-LD, se está bloqueada e o que seria extraído. Também salva HTML e
screenshot em `probe-out/`. Se não houver JSON-LD, crie `tracker/sites/<loja>.py` com uma
função `extract(page)` que devolve `[{name, price, old_price, url, image, currency}]` e registre
em `tracker/sites/__init__.py`.

### Arquivos de afiliados (North Face, Columbia, New Balance...)
Os sites da North Face, da Columbia e da New Balance bloqueiam acesso automatizado. A alternativa oficial é o arquivo
de produtos do programa de afiliados de cada marca. Com a URL do arquivo em mãos:

1. **Settings → Secrets and variables → Actions → New repository secret:** `TNF_FEED_URL`,
   `COLUMBIA_FEED_URL` e/ou `NEWBALANCE_FEED_URL`.
2. No `sites.txt`, descomente as linhas `feed "..." ${...}`.

Aceita CSV/TSV (também `.gz`) com colunas comuns (`title`/`name`, `link`/`url`, `image_link`,
`price`, `sale_price`...). A URL fica só no segredo e não aparece no site nem nos JSON.

## Rodar localmente

```bash
pip install -r requirements.txt
python -m playwright install chromium
python -m pytest -q        # testes (offline)
python run.py              # coleta de hoje + gera site/
python run.py --build-only # só regera o site
cd site && python -m http.server 8000   # abrir http://localhost:8000
```

O site lê os JSON com `fetch`, então precisa ser aberto por um servidor (não por `file://`).
