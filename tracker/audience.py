"""Público de cada produto: "mulher", "homem", "crianca" ou "unissex".

As lojas indicam isso de jeitos diferentes; aqui usamos o nome e o link:
  On:        /mens/, /womens/, /unisex/, /kids/  e  "– Men –"
  Arc'teryx: "... Men's" / "... Women's"  e  /shop/mens/
  Patagonia: "M's", "W's", "K's", "Kids'", "Baby"
  Carhartt:  "Women's", "Boys'", "Girls'", "(Baby)"... (o extrator da Carhartt usa
             a classificação de gênero da própria loja, que é mais completa)
Sem nenhuma marcação (mochila, boné...): "unissex".
"""
import re

AUDIENCES = ("mulher", "homem", "crianca", "unissex")

_KIDS = re.compile(
    r"\b(kids?|kid's|kids'|boys?|boys'|girls?|girls'|bab(?:y|ies)|toddlers?|child(?:ren)?|youth|"
    r"infants?|juniors?|K's)\b|/kids/", re.I)
_WOMEN = re.compile(r"\b(women'?s?|womens|W's|ladies)\b|/womens/", re.I)
_MEN = re.compile(r"\b(men'?s?|mens|M's)\b|/mens/", re.I)
_UNISEX = re.compile(r"\bunisex\b|/unisex/", re.I)


def classify(*texts):
    t = " ".join(x for x in texts if x)
    if _KIDS.search(t):
        return "crianca"
    if _UNISEX.search(t):
        return "unissex"
    women, men = bool(_WOMEN.search(t)), bool(_MEN.search(t))
    if women and men:
        return "unissex"
    if women:
        return "mulher"
    if men:
        return "homem"
    return "unissex"


def from_store_label(label):
    """Rótulos de gênero das lojas ("Men's", "Women's", "Boys'", "Unisex"...) -> público."""
    return classify(label) if label else None


def combine(audiences):
    """Um produto em várias categorias da loja (ex.: Men's e Women's) -> um público."""
    a = set(audiences)
    if "crianca" in a:
        return "crianca"
    if "unissex" in a or {"mulher", "homem"} <= a:
        return "unissex"
    return next(iter(a)) if a else None
