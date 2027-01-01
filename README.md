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
   **Boas maneiras** (`tracker/polite.py`):
   - uma página por vez, uma vez por dia, com pelo menos 20 s entre páginas do mesmo domínio
     (`PROMO_TRACKER_MIN_INTERVAL`), ou o `Crawl-delay` do robots.txt, se maior;
   - lê o **robots.txt** de cada domínio e não visita o que ele proíbe (RFC 9309, com curingas
     `*` e `$`; robots.txt com 4xx = sem regras; com 5xx ou sem resposta = domínio pulado no dia);
   - **429**: espera o `Retry-After` (até 2 min) e tenta **uma** vez; se a loja pedir mais
     tempo ou recusar de novo, as outras páginas dela ficam para o dia seguinte;
   - **403 nunca é repetido**, e depois de uma recusa o domínio não é mais visitado na execução;
   - feeds de afiliados: backoff exponencial com jitter em 429/5xx/falha de rede, respeitando
     `Retry-After`;
   - **identificação**: o User-Agent leva `PromoTracker/1.1`. Crie a variável
     `PROMO_TRACKER_CONTACT` (**Settings → Secrets and variables → Actions → Variables**) com
     a URL do projeto ou um e-mail; ela vira `PromoTracker/1.1 (+contato)`, para a loja saber
     quem acessa e como pedir para parar.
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
| Patagonia | 💻 coletada no **seu computador** (para o GitHub a loja responde "em manutenção") | extrator próprio; desconto **por cor**, cada produto+cor é um item (`...84684.html?dwvar_84684_color=WLWT`) |
| Arc'teryx | ✅ | extrator próprio; percorre a página toda (os cartões só são montados quando aparecem na tela) |
| Carhartt | ✅ | extrator próprio; clica em "See 24 more" até carregar tudo |
| On | ✅ | extrator próprio na página "Last Season"; clica em "Show more" até carregar tudo; cada produto+cor é um item |
| Zara | 💻 coletada no **seu computador** (para o GitHub a loja responde 403 do Akamai); liquidação feminina e masculina (EUA) | extrator próprio; a página mostra só ~80 produtos, então pede a lista completa da categoria numa única chamada ao endpoint que o próprio site usa (`/category/<id>/products?ajax=true`, permitido no robots.txt) — ~3.300 itens |
| The North Face | 🚫 anti-robô (PerimeterX) | usar feed de afiliados |
| Columbia | 🚫 anti-robô (PerimeterX/Cloudflare) | usar feed de afiliados |
| New Balance | 🚫 403 do Akamai na página de ofertas | usar feed de afiliados |
| Peak Performance | 🚫 anti-robô (PerimeterX, "Press & Hold") já na página inicial | usar feed de afiliados |
| Ortovox | 🚫 403 em todas as páginas, inclusive a inicial | usar feed de afiliados |
| Lacoste | 🚫 403 do Akamai já na página inicial (lacoste.com/us) | usar feed de afiliados |
| Ralph Lauren | 🚫 anti-robô (PerimeterX, "Press & Hold") já na página inicial | usar feed de afiliados |
| Salomon | 🚫 anti-robô (PerimeterX, com captcha) já na página inicial (salomon.com/en-us) | usar feed de afiliados |
| Uniqlo | 🚫 403 do Akamai já na página inicial (uniqlo.com/us/en); o robots.txt responde normalmente | testar no seu computador (`python tools/probe.py https://www.uniqlo.com/us/en/`) |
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

## Coletar no seu computador (Patagonia e Zara)

A Patagonia mostra uma página de "manutenção" e a Zara responde 403 para acessos vindos de
servidores de nuvem, como o GitHub. Por isso as linhas delas no `sites.txt` começam com `local`: o GitHub as pula,
e o script `coletar_no_computador.py` as coleta pela sua conexão, uma vez por dia, e envia
o resultado. O GitHub republica o site sozinho (workflow **Publicar site**). Se o seu
computador ficar 3 dias sem conseguir coletar, a execução diária do GitHub avisa por e-mail.

### Uma vez só: preparar o computador

1. Instale o **Python 3.13** (python.org; no Windows marque "Add python.exe to PATH") e o
   **Git** (git-scm.com).
2. Baixe o repositório e instale as dependências:

   ```
   git clone https://github.com/rocampos7/promocoes.git
   cd promocoes
   python -m venv .venv
   ```
   Windows: `.venv\Scripts\pip install -r requirements.txt` e
   `.venv\Scripts\python -m playwright install chromium`

   Mac: `.venv/bin/pip install -r requirements.txt` e
   `.venv/bin/python -m playwright install chromium`
3. Rode uma vez à mão (no Windows, `.venv\Scripts\python`):

   ```
   .venv/bin/python coletar_no_computador.py
   ```
   Na primeira vez o Git pede para entrar na sua conta do GitHub (abre o navegador).
   Ao final aparece "enviado ao GitHub" e o site é atualizado em 1–2 minutos.

### Todo dia, sozinho

**Windows** — no Prompt de Comando, dentro da pasta `promocoes`:

```
schtasks /create /tn "Promocoes Patagonia" /sc daily /st 09:00 /tr "\"%cd%\.venv\Scripts\python.exe\" \"%cd%\coletar_no_computador.py\""
```

**Mac** — `crontab -e` e acrescente (troque o caminho pelo da sua pasta):

```
0 9 * * * cd ~/promocoes && .venv/bin/python coletar_no_computador.py
```

O computador precisa estar ligado (e não dormindo) no horário. Escolha um horário diferente
das 07:17, quando roda o GitHub. O registro de cada execução fica em `coleta-local.log`.
