import pytest
from tracker.audience import classify, combine, from_store_label


@pytest.mark.parametrize("name,url,esperado", [
    # On: link e nome
    ("Cloudmonster 3 – Women – Running", "https://www.on.com/en-us/products/cloudmonster-3-w-3wg1003/womens/x", "mulher"),
    ("Focus Tech Hoodie – Men – All-day wear", "https://www.on.com/en-us/products/x/mens/y", "homem"),
    ("Track Jacket Beams – Unisex – Recovery", "https://www.on.com/en-us/products/x/unisex/y", "unissex"),
    ("Cloud Sky – Kids", "https://www.on.com/en-us/products/x/kids/y", "crianca"),
    # Arc'teryx
    ("Belfry Pant Women's", "https://arcteryx.com/us/en/shop/womens/belfry-pant", "mulher"),
    ("Sabre Pant Men's", "https://arcteryx.com/us/en/shop/mens/sabre-pant-8928", "homem"),
    ("Mantis 26 Backpack", "https://arcteryx.com/us/en/shop/mantis-26-backpack", "unissex"),
    # Patagonia
    ("W's Down Sweater™ – Wool White", "https://www.patagonia.com/product/womens-down-sweater/84684.html", "mulher"),
    ("M's Better Sweater® Jacket", "https://www.patagonia.com/product/mens-better-sweater/25528.html", "homem"),
    ("Baby Retro-X® Jacket", "https://www.patagonia.com/product/baby-retro-x/61025.html", "crianca"),
    ("K's Nano Puff® Hoody", "https://www.patagonia.com/product/kids-nano-puff/84212.html", "crianca"),
    # Carhartt (pelo nome)
    ("Girls' 2-Piece Long Sleeve Farm Print Bodysuit Set (Baby)", "https://www.carhartt.com/product/803912/x", "crianca"),
    ("Women's Cross-Flex Flex Panel V-Neck Scrub Top", "https://www.carhartt.com/product/803114/x", "mulher"),
    ("Oakland Leatherette Cap", "https://www.carhartt.com/product/107340/oakland-leatherette-cap", "unissex"),
])
def test_classify(name, url, esperado):
    assert classify(name, url) == esperado


def test_women_nao_confunde_com_men():
    assert classify("Women's jacket", "/shop/womens/jacket") == "mulher"


def test_rotulos_da_loja_e_combinacao():
    assert [from_store_label(x) for x in ["Men's", "Women's", "Unisex", "Boys'", "Girls'"]] == \
        ["homem", "mulher", "unissex", "crianca", "crianca"]
    assert combine(["homem", "mulher"]) == "unissex"
    assert combine(["homem", "crianca"]) == "crianca"
    assert combine(["mulher"]) == "mulher"
    assert combine([]) is None
