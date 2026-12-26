"""Coleta: visita cada fonte e devolve os produtos em promoção."""
import logging
import time
from urllib.parse import urlsplit

from . import polite
from .audience import classify
from .browser import browser, load, jsonld_blocks, Blocked, Partial, RateLimited, Unavailable
from .jsonld import parse_blocks
from .sites import EXTRACTORS, feed

log = logging.getLogger("tracker")


def discount_pct(price, old):
    return round((old - price) / old * 100) if price and old and old > price else 0


def normalize(p, store, source):
    return {
        "id": p["url"],
        "store": store,
        "source": source,
        "name": (p.get("name") or "").strip(),
        "price": round(float(p["price"]), 2),
        "old_price": round(float(p["old_price"]), 2),
        "discount_pct": discount_pct(p["price"], p["old_price"]),
        "currency": p.get("currency") or "USD",
        "price_from": bool(p.get("price_from")),   # True = "a partir de" (faixa de preços)
        "audience": p.get("audience") or classify(p.get("name"), p["url"]),  # mulher/homem/crianca/unissex
        "url": p["url"],
        "image": p.get("image"),
    }


def extract_from_page(page):
    """Produtos de uma página já carregada: JSON-LD primeiro, depois o extrator da loja."""
    _, items = parse_blocks(jsonld_blocks(page), page.url)
    items = [i for i in items if i["url"] and i["price"] and i["old_price"]]
    if items:
        return items, "json-ld"
    host = urlsplit(page.url).netloc.lower().removeprefix("www.")
    extractor = EXTRACTORS.get(host)
    if extractor is None:
        raise LookupError(f"sem JSON-LD de produtos e sem extrator para {host}")
    return extractor(page), f"extrator {host}"


def _from_page(ctx, src):
    page, _ = load(ctx, src.url)
    try:
        return extract_from_page(page)
    finally:
        page.close()


def polite_visit(src, visit, robots, gate, sleep=time.sleep):
    """Visita uma página respeitando robots.txt, o intervalo por domínio e o 429.
    Depois de uma recusa, o domínio fica fechado até a próxima execução."""
    host = polite.host_key(src.url)
    if why := gate.closed(host):
        raise Blocked(f"não visitada: {host} recusou antes nesta execução ({why})")
    ok, why = robots.allowed(src.url)
    if not ok:
        gate.close(host, why)
        raise Blocked(why)
    for attempt in range(2):          # no máximo uma nova tentativa, e só para 429
        gate.wait(host, robots.crawl_delay(src.url))
        try:
            return visit()
        except RateLimited as e:
            wait = e.retry_after if e.retry_after is not None else polite.DEFAULT_429_WAIT
            if attempt or wait > polite.MAX_RETRY_AFTER:
                gate.close(host, str(e))
                raise
            log.info("%s pediu para ir mais devagar; nova tentativa em %.0fs", host, wait)
            sleep(wait)
        except Blocked as e:
            gate.close(host, str(e))
            raise
        finally:
            gate.done(host)


def collect(sources, robots=None, gate=None):
    """Devolve (status_por_fonte, produtos). Nunca lança: falhas viram status."""
    statuses, products = [], {}
    pages = [s for s in sources if s.kind == "page"]
    results = []
    if pages:
        robots = robots or polite.shared_robots()
        gate = gate or polite.HostGate()
        with browser() as ctx:
            for src in pages:
                results.append((src, _run(lambda: polite_visit(
                    src, lambda: _from_page(ctx, src), robots, gate))))
    for src in (s for s in sources if s.kind == "feed"):
        results.append((src, _run(lambda: (feed.fetch(src.url), "feed de afiliados"))))

    for src, (status, message, items) in results:
        count = 0
        for it in items:
            if not it.get("url") or not it.get("price") or not it.get("old_price") or it["price"] >= it["old_price"]:
                continue
            p = normalize(it, src.store, src.label)
            products.setdefault(p["id"], p)
            count += 1
        statuses.append({"source": src.label, "store": src.store, "kind": src.kind,
                         "status": status, "message": message, "count": count})
        log.info("%-8s %-45s %s (%d itens)", status, src.label[:45], message, count)
    return statuses, list(products.values())


def _run(fn):
    try:
        items, method = fn()
        return "ok", method, items
    except Blocked as e:
        return "bloqueado", str(e), []
    except Unavailable as e:
        return "indisponivel", str(e), []
    except Partial as e:
        return "parcial", str(e), e.items
    except Exception as e:  # noqa: BLE001 — uma loja com erro não derruba as outras
        return "erro", f"{type(e).__name__}: {e}"[:300], []
