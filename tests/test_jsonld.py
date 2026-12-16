import json
from tracker.jsonld import parse_blocks


def test_itemlist_com_preco_riscado():
    blk = json.dumps({"@context": "https://schema.org", "@graph": [{"@type": "ItemList", "itemListElement": [
        {"@type": "ListItem", "item": {"@type": "Product", "name": "Jaqueta", "url": "/p/1", "image": ["a.jpg"],
         "offers": {"@type": "Offer", "price": "79.99", "priceCurrency": "USD",
                    "priceSpecification": [{"@type": "UnitPriceSpecification",
                                            "priceType": "https://schema.org/StrikethroughPrice", "price": 120}]}}},
        {"@type": "ListItem", "item": {"@type": "Product", "name": "Gorro", "url": "/p/2",
         "offers": {"@type": "AggregateOffer", "lowPrice": 20, "highPrice": 35}}}]}]})
    types, prods = parse_blocks(["{inválido", blk], "https://loja.com/sale")
    assert "ItemList" in types
    assert prods[0] == {"name": "Jaqueta", "price": 79.99, "old_price": 120.0, "url": "https://loja.com/p/1",
                        "image": "a.jpg", "currency": "USD"}
    assert prods[1]["old_price"] is None   # faixa de preço não é desconto
