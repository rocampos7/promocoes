"""Extratores específicos por loja, usados quando a página não tem JSON-LD de produtos."""
from . import arcteryx, carhartt, on, patagonia, zara

# domínio (sem www) -> função(page) -> lista de produtos
EXTRACTORS = {
    "patagonia.com": patagonia.extract,
    "arcteryx.com": arcteryx.extract,
    "carhartt.com": carhartt.extract,
    "on.com": on.extract,
    "zara.com": zara.extract,
}
