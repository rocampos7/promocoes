"""Carhartt (SAP Spartacus/Angular). Sem JSON-LD de produtos; lê os cartões da grade.

Preços vêm em faixa: 'Original Price: $66.99 — $71.99  Now: $40.19 — $43.19'.
A listagem mostra 24 por vez, com o botão "See 24 more".
"""
from urllib.parse import urljoin

import re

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


def extract(page):
    errors = []
    page.on("response", lambda r: errors.append(f"{r.status} {r.url[:100]}")
            if r.status >= 400 and "carhartt.com" in r.url else None)
    expand(page, ITEM, more_button=MORE, errors=errors)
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
        out.append({"name": t["name"].title() if t["name"].isupper() else t["name"],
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
