"""Testa uma ou mais URLs com o mesmo código da coleta diária e mostra o que seria extraído.

    python tools/probe.py https://www.loja.com/sale [...]

Também salva HTML e screenshot em probe-out/ para ajudar a criar um extrator novo.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tracker.browser import browser, load, jsonld_blocks, Blocked, Partial, Unavailable  # noqa: E402
from tracker.collect import extract_from_page  # noqa: E402
from tracker.jsonld import parse_blocks  # noqa: E402
from tracker.polite import Robots  # noqa: E402
from tracker.urls import clean_url, store_name  # noqa: E402

OUT = ROOT / "probe-out"
OUT.mkdir(exist_ok=True)

robots = Robots()
with browser() as ctx:
    for raw in sys.argv[1:]:
        url = clean_url(raw)
        key = store_name(url)
        print(f"\n=== {key}: {url}")
        ok, why = robots.allowed(url)
        if not ok:
            print(f"  ROBOTS.TXT: {why} — página não visitada")
            continue
        print("  robots.txt: permitido | Crawl-delay:", robots.crawl_delay(url) or "—")
        try:
            page, status = load(ctx, url)
            (OUT / f"{key}.html").write_text(page.content())
            page.screenshot(path=str(OUT / f"{key}.png"))
            types, _ = parse_blocks(jsonld_blocks(page), page.url)
            print("  status:", status, "| título:", page.title())
            print("  tipos JSON-LD:", sorted(types) or "nenhum")
            try:
                items, method = extract_from_page(page)   # mesma página: uma visita só
            except Partial as e:
                items, method = e.items, f"PARCIAL — {e}"
        except (Blocked, Unavailable) as e:
            print(f"  {type(e).__name__.upper()}: {e}")
            continue
        except Exception as e:  # noqa: BLE001
            print(f"  ERRO: {type(e).__name__}: {e}")
            continue
        promos = [i for i in items if i.get("price") and i.get("old_price") and i["price"] < i["old_price"]]
        print(f"  método: {method} | itens: {len(items)} | em promoção: {len(promos)}")
        for p in promos[:10]:
            print("   ", json.dumps(p, ensure_ascii=False)[:230])
