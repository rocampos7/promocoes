"""Rastreador de promoções — execução diária.

    python run.py                 coleta, compara, salva data/AAAA-MM-DD.json e gera site/
    python run.py --build-only    só gera o site a partir de data/
    python run.py --date 2026-12-16   grava com outra data (útil para testes)
    python run.py --local         coleta só as linhas "local" do sites.txt (no seu computador)

Sem --local, as linhas "local" são puladas. Cada execução junta o que coletou ao arquivo
do dia, sem apagar o que a outra parte (nuvem ou computador) já gravou nele.
"""
import argparse
import datetime as dt
import json
import logging
import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

from tracker.collect import collect
from tracker.compare import compare
from tracker.config import load_sources
from tracker.site import build
from tracker.storage import load_history, save_day

TZ = ZoneInfo("America/Sao_Paulo")


def run_day(date, sources_file, data_dir, local=False):
    """Coleta as fontes desta parte (nuvem ou computador) e junta ao arquivo do dia.
    Devolve (dia, histórico, fontes_coletadas_agora)."""
    all_sources, warnings = load_sources(sources_file)
    for w in warnings:
        logging.warning(w)
    sources = [s for s in all_sources if s.local == local]
    statuses, products = collect(sources) if sources else ([], [])
    history = load_history(data_dir, before=date)
    marked, removed, ref_date = compare(statuses, products, history)
    for p in marked:
        p["first_seen"] = p.get("first_seen") or date
    for s in statuses:
        s["compared_with"] = ref_date.get(s["source"])

    # O que a outra parte já gravou hoje fica (se a fonte ainda está no sites.txt).
    ran = {s["source"] for s in statuses}
    known = [s.label for s in all_sources]
    path = Path(data_dir) / f"{date}.json"
    before = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    kept = {x["source"] for x in before.get("sources", []) if x["source"] not in ran and x["source"] in known}
    statuses = sorted([x for x in before.get("sources", []) if x["source"] in kept] + statuses,
                      key=lambda x: known.index(x["source"]) if x["source"] in known else len(known))
    marked += [p for p in before.get("products", []) if p["source"] in kept]
    removed += [p for p in before.get("removed", []) if p["source"] in kept]

    order = {"NOVO": 0, "BAIXOU": 1, "MANTEVE": 2}
    marked.sort(key=lambda p: (order[p["status"]], -p["discount_pct"], p["name"]))
    day = {
        "date": date,
        "generated_at": dt.datetime.now(TZ).isoformat(timespec="seconds"),
        "first_run": before.get("first_run", not history),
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
    return day, history, ran


def stale_local(day, history, local_labels, days=3):
    """Avisos para fontes "local" que funcionaram antes mas não são coletadas há N dias
    (o computador ficou desligado, o agendamento parou...)."""
    out = []
    today = dt.date.fromisoformat(day["date"])
    for label in local_labels:
        last = None
        for d in [day] + list(reversed(history)):
            if any(x["source"] == label and x["status"] == "ok" for x in d.get("sources", [])):
                last = dt.date.fromisoformat(d["date"])
                break
        if last and (today - last).days >= days:
            out.append(f"{label}: a coleta no seu computador não funciona desde {last.isoformat()}")
    return out


def alerts_for(day, history, days_unavailable=3, only=None):
    """Fontes que merecem aviso: bloqueio, erro, ou indisponível por N dias seguidos.
    only: avalia só estas fontes (as coletadas nesta execução)."""
    out = []
    for s in day["sources"]:
        if only is not None and s["source"] not in only:
            continue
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
    ap.add_argument("--local", action="store_true", help='coleta só as linhas "local" do sites.txt')
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if a.build_only:
        out, n = build(a.data, a.out)
        logging.info("site gerado em %s/ (%d dias)", out, n)
        return 0
    day, history, ran = run_day(a.date, a.sites, a.data, local=a.local)
    out, n = build(a.data, a.out)
    logging.info("site gerado em %s/ (%d dias)", out, n)
    alerts = alerts_for(day, history, only=ran)
    if not a.local:
        local_labels = [s.label for s in load_sources(a.sites)[0] if s.local]
        alerts += stale_local(day, history, local_labels)
    write_summary(day, alerts)
    for msg in alerts:
        logging.warning("ATENÇÃO: %s", msg)
    if not ran:
        logging.info("nenhuma fonte %s no %s", 'marcada "local"' if a.local else "para a nuvem", a.sites)
        return 2 if alerts else 0
    if not any(s["status"] == "ok" for s in day["sources"] if s["source"] in ran):
        logging.error("nenhuma fonte funcionou hoje")
        return 1
    return 2 if alerts else 0   # código != 0 faz o GitHub avisar por e-mail


if __name__ == "__main__":
    sys.exit(main())
