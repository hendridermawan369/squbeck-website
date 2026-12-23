"""Distributor ordering: the example data looks like one real market, and a buyer can complete an order end to end."""
import re

from backend.api import ordering_data as OD

API = "/api/v1/demos/ordering"
# Trade price per unit a distributor would plausibly pay in Indonesia (IDR), by product type: low and high bound.
PLAUSIBLE_UNIT_PRICE = {
    "Mineral water": (1_500, 25_000), "Instant noodles": (2_000, 4_500), "Cooking oil": (12_000, 45_000),
    "Shampoo": (10_000, 40_000), "Detergent powder": (10_000, 40_000), "Toothpaste": (6_000, 25_000),
}


def test_one_market_one_currency_and_whole_case_prices():
    prods = list(OD.products().values())
    assert OD.CURRENCY == "IDR" and 30 <= len(prods) <= 80
    assert {p["category"] for p in prods} == set(OD.CATEGORIES) and len(OD.CATEGORIES) <= 5
    for p in prods:
        assert isinstance(p["unit_price"], int) and 1_000 <= p["unit_price"] <= 60_000, p
        assert p["case_price"] == p["unit_price"] * p["case_size"], p
        assert p["case_size"] in (1, 6, 12, 24, 36, 40, 48), p
        assert p["available_units"] == p["available_cases"] * p["case_size"]
        lo_hi = PLAUSIBLE_UNIT_PRICE.get(p["type"])
        if lo_hi:
            assert lo_hi[0] <= p["unit_price"] <= lo_hi[1], (p["name"], p["unit_price"])
    water = next(p for p in prods if p["name"] == "Mineral water Still 600 ml")
    assert water["unit_price"] < 5_000 and water["case_size"] == 24
    # bigger packs of the same product cost more per unit of product, never less than a smaller pack's unit price
    w15 = next(p for p in prods if p["name"] == "Mineral water Still 1.5 L")
    assert w15["unit_price"] > water["unit_price"]
    assert sum(p["available_cases"] == 0 for p in prods) >= 1 and sum(p["available_cases"] > 20 for p in prods) > len(prods) / 2


def test_each_account_is_named_once_and_understandable():
    labels = [a["label"] for a in OD.ACCOUNTS]
    names = [a["name"] for a in OD.ACCOUNTS]
    assert len(set(labels)) == len(labels) and len(set(names)) == len(names)
    for a in OD.ACCOUNTS:
        assert re.fullmatch(r"(CV|PT|UD) [A-Z][\w ]+ · [A-Z][a-z]+", a["label"]), a["label"]
        assert 100_000_000 <= a["credit_limit"] <= 1_000_000_000
        assert 0 < OD.open_value(a["code"]) < a["credit_limit"] / 2, "open orders should leave room to order"


def test_catalog_api_filters_by_category_and_reports_currency(client):
    d = client.get(f"{API}/catalog?size=60").json()
    assert d["currency"] == "IDR" and d["categories"] == OD.CATEGORIES and d["total"] == len(OD.products())
    drinks = client.get(f"{API}/catalog?category=Drinks&size=60").json()
    assert drinks["total"] and all(p["category"] == "Drinks" for p in drinks["items"])
    assert len(drinks["types"]) <= 6
    assert client.get(f"{API}/catalog?q=noodles").json()["total"] == 3
    assert all(p["available_cases"] > 0 for p in client.get(f"{API}/catalog?in_stock=true&size=60").json()["items"])
    accts = client.get(f"{API}/distributors").json()
    assert [a["label"] for a in accts["items"]] == [a["label"] for a in OD.ACCOUNTS]


def test_full_order_flow_with_every_server_check(client):
    acct = OD.ACCOUNTS[0]["code"]
    hist = client.get(f"{API}/orders?distributor={acct}").json()
    assert hist["items"] and hist["open_value"] == OD.open_value(acct) and len(hist["usual"]) >= 2
    stocked = [p for p in OD.products().values() if p["available_cases"] >= 10]
    a, b = stocked[0], stocked[1]
    lines = [{"sku": a["sku"], "quantity": 3 * a["case_size"]}, {"sku": b["sku"], "quantity": 2 * b["case_size"]}]
    ok = client.post(f"{API}/quote", json={"distributor": acct, "lines": lines}).json()
    assert ok["can_submit"] and not ok["problems"]
    assert ok["subtotal"] == 3 * a["case_price"] + 2 * b["case_price"] and ok["total"] == ok["subtotal"] - ok["discount"]
    assert ok["delivery_by"] > OD.AS_OF.isoformat()
    # broken case
    bad = client.post(f"{API}/quote", json={"distributor": acct, "lines": [{"sku": a["sku"], "quantity": a["case_size"] + 1}]}).json()
    assert not bad["can_submit"] and any("one case" in x for x in bad["problems"])
    # sold out
    out = next(p for p in OD.products().values() if p["available_cases"] == 0)
    sold = client.post(f"{API}/quote", json={"distributor": acct, "lines": [{"sku": out["sku"], "quantity": out["case_size"]}]}).json()
    assert any("out of stock" in x for x in sold["problems"])
    # big order: discount applies, and a small account's credit refuses it
    big = max(OD.products().values(), key=lambda p: p["case_price"] * p["available_cases"])
    large = [{"sku": big["sku"], "quantity": big["available_units"]}]
    rich = client.post(f"{API}/quote", json={"distributor": "D-SBY-021", "lines": large}).json()
    assert rich["discount"] > 0
    small = client.post(f"{API}/quote", json={"distributor": "D-MKS-012", "lines": large * 1 + [
        {"sku": p["sku"], "quantity": p["available_units"]} for p in list(OD.products().values()) if p["available_cases"] > 100][:12]}).json()
    assert any("credit limit" in x for x in small["problems"])



def test_one_product_on_two_lines_is_checked_on_its_total(client):
    acct = "D-SBY-021"  # the largest credit limit, so only stock can refuse this quote
    p = next(x for x in OD.products().values() if x["available_cases"] >= 2 and x["available_cases"] % 2 == 0)
    half = p["available_units"] // 2 + p["case_size"]  # each line alone fits in stock; together they exceed it
    lines = [{"sku": p["sku"], "quantity": half}, {"sku": p["sku"], "quantity": half}]
    assert half <= p["available_units"] < 2 * half
    q = client.post(f"{API}/quote", json={"distributor": acct, "lines": lines}).json()
    assert not q["can_submit"] and any(f"only {p['available_units']} units" in x for x in q["problems"]), q["problems"]
    assert len(q["lines"]) == 1 and q["lines"][0]["quantity"] == 2 * half
    assert q["subtotal"] == 2 * half * p["unit_price"]
    # two lines that together fit are priced as one line, at the combined quantity
    one = client.post(f"{API}/quote", json={"distributor": acct, "lines": [{"sku": p["sku"], "quantity": p["case_size"]}] * 2}).json()
    assert one["can_submit"] and len(one["lines"]) == 1 and one["lines"][0]["cases"] == 2

def test_demo_page_has_a_short_title_and_a_mobile_cart_bar(client):
    from backend.content import catalog
    assert catalog.PROJECT_BY_SLUG["distributor-ordering-portal"]["title"] == "Distributor ordering"
    html = client.get("/portfolio/distributor-ordering-portal/demo").text
    assert "data-cart-bar" in html and "data-usual" in html and "USD" not in html
    assert 'name="ptype"' not in html  # the long product-type radio list is gone
