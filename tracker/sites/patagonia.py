"""Patagonia (Salesforce Commerce Cloud).

A página não tem JSON-LD. Cada <product-tile> traz um JSON de analytics (data-gtm) com o nome,
e cada bolinha de cor (swatch) traz preço de venda e preço de lista daquela cor:
    data-color, data-sale-price, data-list-price, data-discount-percent
O desconto é por cor, então cada produto+cor em promoção vira um item, com o link da cor.
"""
from urllib.parse import urljoin

BASE = "https://www.patagonia.com"

JS = r"""
() => [...document.querySelectorAll('product-tile[data-pid]')].map(t => {
  let gtm = {};
  try { gtm = JSON.parse(t.dataset.gtm || '[]')[0].ecommerce.items[0]; } catch (e) {}
  const a = t.querySelector('a[href*="/product/"]');
  const images = {};
  t.querySelectorAll('.product-tile__image[data-color]').forEach(d => {
    const m = d.querySelector('meta[itemprop="image"]');
    if (m && !images[d.dataset.color]) images[d.dataset.color] = m.getAttribute('content');
  });
  const swatches = [...t.querySelectorAll('[data-color][data-list-price]')].map(s => ({
    color: s.dataset.color,
    color_name: (s.getAttribute('title') || '').replace(/\s*\([^)]*\)\s*$/, ''),
    sale: s.dataset.salePrice || s.dataset.salePriceMin,
    list: s.dataset.listPrice || s.dataset.listPriceMax,
    pct: s.dataset.discountPercent,
  }));
  return { pid: t.dataset.pid, name: gtm.item_name || null, currency: gtm.currency || 'USD',
           href: a ? a.getAttribute('href') : null, images, swatches };
})
"""


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def extract(page):
    out, seen = [], set()
    for t in page.evaluate(JS):
        if not t["href"] or not t["name"]:
            continue
        path = t["href"].split("?")[0]
        for s in t["swatches"]:
            price, old = _f(s["sale"]), _f(s["list"])
            if not price or not old or price >= old:
                continue  # sem promoção nesta cor
            url = urljoin(BASE, f"{path}?dwvar_{t['pid']}_color={s['color']}")
            if url in seen:
                continue
            seen.add(url)
            out.append({
                "name": f"{t['name']} – {s['color_name']}" if s["color_name"] else t["name"],
                "price": price,
                "old_price": old,
                "url": url,
                "image": t["images"].get(s["color"]) or next(iter(t["images"].values()), None),
                "currency": t["currency"],
            })
    return out
