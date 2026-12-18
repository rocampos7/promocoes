"""Carhartt (SAP Spartacus/Angular). Sem JSON-LD de produtos; lê os cartões da grade.

Preços vêm em faixa: 'Original Price: $66.99 — $71.99  Now: $40.19 — $43.19'.
A listagem mostra 24 por vez, com o botão "See 24 more".
"""
from urllib.parse import urljoin

import logging
import re

from ..audience import combine, from_store_label
from ..browser import Partial, debug_screenshot, expand
from .util import from_ranges

BASE = "https://www.carhartt.com"
ITEM = ".product-grid-item"

JS = r"""
() => [...document.querySelectorAll('.product-grid-item')].map(e => {
  const a = e.querySelector('a.cx-product-image-container[href]');
  const img = e.querySelector('cx-media img');
  const txt = s => { const x = e.querySelector(s); return x ? x.textContent.trim() : ''; };
  return {
    href: a ? a.getAttribute('href') : null,
    name: txt('.product-name-label'),
    original: txt('.price-range-container .strike-through .price-range'),
    now: txt('.price-range-container .product-price .price-range'),
    image: img ? (img.getAttribute('src') || img.getAttribute('data-src')) : null,
  };
})
"""


MORE = "button:has-text('See'):has-text('more'), a:has-text('See'):has-text('more')"


SEARCH = "https://api-c4prd1.carhartt.com/ws/v2/carhartt/products/search"

# Pede ao serviço de busca da Carhartt, de dentro da página e como o filtro "Gender" do
# site faz, os códigos de produto de cada gênero na mesma listagem.
GENDER_JS = r"""
async ([base, query]) => {
  const call = async (params) => {
    const url = new URL(base);
    Object.entries({lang: 'en', curr: 'USD', countryIsoCode: 'US', ...params})
      .forEach(([k, v]) => url.searchParams.set(k, v));
    const r = await fetch(url, {credentials: 'include'});
    if (!r.ok) throw new Error('HTTP ' + r.status);
    return r.json();
  };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const facets = (await call({query, pageSize: 24, fields: 'products(code),facets(DEFAULT)'})).facets || [];
  const gender = facets.find(f => f.name === 'Gender');
  const out = {};
  for (const v of (gender ? gender.values : [])) {
    out[v.name] = [];
    for (let p = 0, pages = 1; p < pages && p < 30; p++) {
      const j = await call({query: query + ':classification.Gender:' + v.name, currentPage: p,
                            pageSize: 24, fields: 'products(code),pagination(DEFAULT)'});
      pages = (j.pagination || {}).totalPages || 1;
      (j.products || []).forEach(x => out[v.name].push(String(x.code).split('-')[0]));
      await sleep(250);
    }
  }
  return out;
}
"""


def store_audiences(page, search_url):
    """código do produto -> público, segundo o filtro de gênero da própria Carhartt."""
    base, query = SEARCH, ":relevance:allCategories:sale"
    if search_url:
        from urllib.parse import parse_qs, urlsplit
        base = search_url.split("?")[0]
        query = parse_qs(urlsplit(search_url).query).get("query", [query])[0]
    by_gender = page.evaluate(GENDER_JS, [base, query])
    found = {}
    for label, codes in by_gender.items():
        aud = from_store_label(label)
        for c in codes:
            found.setdefault(c, []).append(aud)
    return {c: combine(a) for c, a in found.items()}


def extract(page):
    errors, searches = [], []
    page.on("response", lambda r: errors.append(f"{r.status} {r.url[:100]}")
            if r.status >= 400 and "carhartt.com" in r.url else None)
    page.on("request", lambda r: searches.append(r.url) if "products/search" in r.url else None)
    expand(page, ITEM, more_button=MORE, errors=errors)
    try:
        audiences = store_audiences(page, searches[0] if searches else None)
    except Exception as e:  # sem isso, o público sai pelo nome do produto
        logging.getLogger("tracker").warning("carhartt: classificação de gênero indisponível (%s)", e)
        audiences = {}
    out, seen = [], set()
    for t in page.evaluate(JS):
        r = from_ranges(t["original"], t["now"])
        if not t["href"] or not r:
            continue
        url = urljoin(BASE, t["href"])
        if url in seen:
            continue
        seen.add(url)
        price, old, is_range = r
        code = url.split("/product/")[1].split("/")[0] if "/product/" in url else None
        out.append({"audience": audiences.get(code),
                    "name": t["name"].title() if t["name"].isupper() else t["name"],
                    "price": price, "old_price": old, "price_from": is_range,
                    "url": url, "image": t["image"], "currency": "USD"})
    m = re.search(r"([\d,]+)\s+items\b", page.inner_text("body"))
    total, loaded = (int(m.group(1).replace(",", "")) if m else None), page.locator(ITEM).count()
    if total and loaded < total:
        more = page.locator(MORE).first
        button = "visível" if more.count() and more.is_visible() else "não encontrado"
        debug_screenshot(page, "carhartt")
        raise Partial(out, f"carregou {loaded} de {total} itens; botão 'See more': {button}; "
                           f"problemas: {errors[:3] or 'nenhum'}")
    return out
