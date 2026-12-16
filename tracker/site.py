"""Gera o site estático: index.html + data/*.json + data/dates.json."""
import json
import shutil
from pathlib import Path

from .storage import day_files

WEB = Path(__file__).parent / "web"


def build(data_dir="data", out_dir="site"):
    out = Path(out_dir)
    if out.exists():
        shutil.rmtree(out)
    (out / "data").mkdir(parents=True)
    shutil.copy(WEB / "index.html", out / "index.html")
    dates = []
    for f in day_files(data_dir):
        shutil.copy(f, out / "data" / f.name)
        dates.append(f.stem)
    (out / "data" / "dates.json").write_text(json.dumps(sorted(dates, reverse=True)))
    (out / ".nojekyll").write_text("")
    return out, len(dates)
