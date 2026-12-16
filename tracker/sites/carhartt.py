"""Carhartt (SAP Spartacus/Angular). Sem JSON-LD de produtos; lê os cartões da grade.

Preços vêm em faixa: 'Original Price: $66.99 — $71.99  Now: $40.19 — $43.19'.
A listagem mostra 24 por vez, com o botão "See 24 more".
"""
from urllib.parse import urljoin

from ..browser import expand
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


def extract(page):
    expand(page, ITEM, more_button="button:has-text('See'):has-text('more'), a:has-text('See'):has-text('more')")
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
    return out
