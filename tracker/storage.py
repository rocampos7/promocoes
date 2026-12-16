"""Leitura e gravação de data/AAAA-MM-DD.json."""
import json
import re
from pathlib import Path

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def day_files(data_dir):
    return sorted(p for p in Path(data_dir).glob("*.json") if DATE_RE.match(p.stem))


def load_history(data_dir, before):
    """Dias salvos com data < before, do mais antigo para o mais recente."""
    return [json.loads(p.read_text(encoding="utf-8")) for p in day_files(data_dir) if p.stem < before]


def save_day(data_dir, day):
    path = Path(data_dir) / f"{day['date']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(day, ensure_ascii=False, indent=1), encoding="utf-8")
    return path
