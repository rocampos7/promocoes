"""Gera o site estático: index.html + data/*.json + data/dates.json."""
import json
import shutil
from pathlib import Path

from .audience import classify
from .storage import day_files

WEB = Path(__file__).parent / "web"


def build(data_dir="data", out_dir="site"):
    out = Path(out_dir)
    if out.exists():
        shutil.rmtree(out)
    (out / "data").mkdir(parents=True)
    shutil.copy(WEB / "index.html", out / "index.html")
    files = day_files(data_dir)
    days = [json.loads(f.read_text(encoding="utf-8")) for f in files]
    # Público conhecido de cada produto (o dia mais recente vence): dias antigos, salvos
    # antes do campo existir, herdam a classificação; sem ela, classifica pelo nome.
    known = {}
    for d in days:
        for p in d.get("products", []) + d.get("removed", []):
            if p.get("audience"):
                known[p["id"]] = p["audience"]
    dates = []
    for f, d in zip(files, days):
        for p in d.get("products", []) + d.get("removed", []):
            p.setdefault("audience", known.get(p["id"]) or classify(p.get("name"), p.get("url")))
        (out / "data" / f.name).write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        dates.append(f.stem)
    (out / "data" / "dates.json").write_text(json.dumps(sorted(dates, reverse=True)))
    (out / ".nojekyll").write_text("")
    return out, len(dates)
