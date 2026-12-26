"""Lê o sites.txt."""
import os
import re
import shlex
from dataclasses import dataclass

from .urls import clean_url, store_name

STORE_NAMES = {"patagonia": "Patagonia", "thenorthface": "The North Face", "columbia": "Columbia",
               "arcteryx": "Arc'teryx", "carhartt": "Carhartt", "newbalance": "New Balance", "on": "On", "zara": "Zara"}


@dataclass
class Source:
    kind: str        # "page" ou "feed"
    store: str       # nome de exibição da loja
    url: str         # URL real (com variáveis já expandidas)
    label: str       # identificador estável e seguro para mostrar (sem segredos)
    local: bool = False  # True = coletada só no seu computador (python coletar_no_computador.py)


def _expand(value: str) -> str:
    def repl(m):
        v = os.environ.get(m.group(1))
        if not v:
            raise KeyError(m.group(1))
        return v
    return re.sub(r"\$\{(\w+)\}", repl, value)


def load_sources(path="sites.txt"):
    sources, warnings = [], []
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            local = line.lower().startswith("local ")
            if local:
                line = line[6:].strip()
            if line.lower().startswith("feed "):
                parts = shlex.split(line)
                if len(parts) != 3:
                    warnings.append(f"sites.txt:{n}: use  feed \"Loja\" URL")
                    continue
                _, store, raw = parts
                try:
                    url = _expand(raw)
                except KeyError as e:
                    warnings.append(f"sites.txt:{n}: variável {e.args[0]} não definida; feed de {store} ignorado")
                    continue
                sources.append(Source("feed", store, url, f"feed:{store}", local))
            else:
                url = clean_url(line)
                key = store_name(url)
                sources.append(Source("page", STORE_NAMES.get(key, key.capitalize()), url, url, local))
    return sources, warnings
