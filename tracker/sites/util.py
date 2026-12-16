import re


def money_values(text):
    """'$66.99 — $71.99' -> [66.99, 71.99]"""
    return [float(m.replace(",", "")) for m in re.findall(r"\$\s*([\d,]+(?:\.\d+)?)", text or "")]


def from_ranges(original_text, now_text):
    """Faixas de preço da listagem -> (preço, preço_antigo, é_faixa).
    Usa o menor preço atual e o menor preço original: conservador e dá o desconto real."""
    orig, now = money_values(original_text), money_values(now_text)
    if not orig or not now:
        return None
    price, old = min(now), min(orig)
    if price >= old:
        return None
    return price, old, len(set(now)) > 1
