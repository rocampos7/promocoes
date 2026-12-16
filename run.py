"""Rastreador de promoções — execução diária.

    python run.py                 coleta, compara, salva data/AAAA-MM-DD.json e gera site/
    python run.py --build-only    só gera o site a partir de data/
    python run.py --date 2026-12-16   grava com outra data (útil para testes)
"""
import argparse
import datetime as dt
import logging
import os
import sys
from zoneinfo import ZoneInfo

from tracker.collect import collect
from tracker.compare import compare
from tracker.config import load_sources
from tracker.site import build
from tracker.storage import load_history, save_day

TZ = ZoneInfo("America/Sao_Paulo")


def run_day(date, sources_file, data_dir):
    sources, warnings = load_sources(sources_file)
    for w in warnings:
        logging.warning(w)
    statuses, products = collect(sources)
    history = load_history(data_dir, before=date)
    marked, removed, ref_date = compare(statuses, products, history)
    for p in marked:
        p["first_seen"] = p.get("first_seen") or date
    order = {"NOVO": 0, "BAIXOU": 1, "MANTEVE": 2}
    marked.sort(key=lambda p: (order[p["status"]], -p["discount_pct"], p["name"]))
    for s in statuses:
        s["compared_with"] = ref_date.get(s["source"])
    day = {
        "date": date,
        "generated_at": dt.datetime.now(TZ).isoformat(timespec="seconds"),
        "first_run": not history,
        "sources": statuses,
        "warnings": warnings,
        "summary": {
            "total": len(marked),
            "novos": sum(p["status"] == "NOVO" for p in marked),
            "baixou": sum(p["status"] == "BAIXOU" for p in marked),
            "saiu": len(removed),
        },
        "products": marked,
        "removed": removed,
    }
    path = save_day(data_dir, day)
    logging.info("salvo %s — %s", path, day["summary"])
    return day, history


def alerts_for(day, history, days_unavailable=3):
    """Fontes que merecem aviso: bloqueio, erro, ou indisponível por N dias seguidos."""
    out = []
    for s in day["sources"]:
        if s["status"] in ("bloqueado", "erro", "parcial"):
            out.append(f"{s['store']} ({s['source']}): {s['status']} — {s['message']}")
        elif s["status"] == "indisponivel":
            streak = 1
            for d in reversed(history):
                prev = next((x for x in d.get("sources", []) if x["source"] == s["source"]), None)
                if not prev or prev["status"] == "ok":
                    break
                streak += 1
            if streak >= days_unavailable:
                out.append(f"{s['store']} ({s['source']}): indisponível há {streak} dias — {s['message']}")
    return out + day.get("warnings", [])


def write_summary(day, alerts):
    """Resumo na página da execução do GitHub Actions."""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    s = day["summary"]
    lines = [f"## Promoções de {day['date']}",
             f"**{s['novos']}** novas · **{s['baixou']}** baixaram · **{s['saiu']}** saíram · **{s['total']}** no total", "",
             "| Loja | Fonte | Status | Itens |", "|---|---|---|---|"]
    lines += [f"| {x['store']} | {x['source']} | {x['status']} | {x['count']} |" for x in day["sources"]]
    if alerts:
        lines += ["", "### ⚠️ Atenção"] + [f"- {a}" for a in alerts]
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(TZ).date().isoformat())
    ap.add_argument("--sites", default="sites.txt")
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default="site")
    ap.add_argument("--build-only", action="store_true")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if a.build_only:
        out, n = build(a.data, a.out)
        logging.info("site gerado em %s/ (%d dias)", out, n)
        return 0
    day, history = run_day(a.date, a.sites, a.data)
    out, n = build(a.data, a.out)
    logging.info("site gerado em %s/ (%d dias)", out, n)
    alerts = alerts_for(day, history)
    write_summary(day, alerts)
    for msg in alerts:
        logging.warning("ATENÇÃO: %s", msg)
    if day["sources"] and not any(s["status"] == "ok" for s in day["sources"]):
        logging.error("nenhuma fonte funcionou hoje")
        return 1
    return 2 if alerts else 0   # código != 0 faz o GitHub avisar por e-mail


if __name__ == "__main__":
    sys.exit(main())
