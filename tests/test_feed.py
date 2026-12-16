import gzip
from tracker.sites.feed import parse

CSV = """title,link,image_link,price,sale_price
Jaqueta A,https://x.com/a,https://x.com/a.jpg,200.00 USD,150.00 USD
Calça B,https://x.com/b,,80.00 USD,80.00 USD
Bota C,https://x.com/c,,"1,200.00 USD","999.90 USD"
"""


def test_csv_so_promocoes():
    out = parse(CSV.encode())
    assert [(p["name"], p["price"], p["old_price"]) for p in out] == [("Jaqueta A", 150, 200), ("Bota C", 999.9, 1200)]
    assert out[0]["currency"] == "USD" and out[0]["image"] == "https://x.com/a.jpg"


def test_tsv_gzip_outros_nomes():
    tsv = "PRODUCT NAME\tBUYURL\tRETAILPRICE\tSALEPRICE\tCURRENCY\nTênis\thttps://x.com/t\t100\t70\tusd\n"
    out = parse(gzip.compress(tsv.encode()))
    assert out == [{"name": "Tênis", "price": 70.0, "old_price": 100.0, "url": "https://x.com/t",
                    "image": None, "currency": "USD"}]
