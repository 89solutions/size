import pytest

from sizefinder.checker import evaluate
from sizefinder.extractors import ProductInfo
from sizefinder.matching import department_matches, normalize_department
from sizefinder.models import Query, Stock, Variant
from sizefinder.search import build_search_text


@pytest.mark.parametrize("text,dept", [
    ("Mens", "men"), ("men's", "men"), ("Women’s", "women"), ("ladies", "women"),
    ("Children", "kids"), ("kids", "kids"), ("junior", "kids"), ("anyone", None), ("", None),
    ("Dr Martens 1460 vegan boots", None), ("womens dr martens 1460", "women"),
])
def test_normalize(text, dept):
    assert normalize_department(text) == dept


def test_department_matching():
    assert department_matches("men", "Dr Martens 1460 Mens Boot") is True
    assert department_matches("men", "Dr Martens 1460 Womens Boot") is False  # "men" not found inside "women"
    assert department_matches("women", "1460 Vegan Unisex") is True
    assert department_matches("kids", "1460 Vegan Unisex Adult") is False
    assert department_matches("men", "Dr. Martens 1460 J Junior Boots") is False
    assert department_matches("men", "1460 J Black") is False          # DM's "J" = junior, title only
    assert department_matches("men", "1460 Vegan Boots") is None          # doesn't say -> accepted
    assert department_matches("men", "1460 Vegan", "tags: mens womens") is True
    assert department_matches("women", "1460 Vegan", "kids boys") is False
    assert department_matches(None, "Womens") is True


def info(title, variants, extra=""):
    return ProductInfo(url="https://s/p", title=title, method="test", variants=variants, extra_text=extra)


def test_evaluate_rejects_other_department():
    v = [Variant("UK 12", None, True)]
    q = Query("Dr Martens 1460", "12", department="men")
    assert evaluate(info("1460 Womens Boot", v), q, "s").status is Stock.NOT_FOUND
    assert evaluate(info("1460 Boot", v), q, "s").status is Stock.IN_STOCK


def test_evaluate_drops_kids_variants_for_adults():
    v = [Variant("UK 12 Junior", None, True), Variant("UK 12", None, False)]
    adult = evaluate(info("1460 Boot", v), Query("1460", "12", department="men"), "s")
    assert adult.status is Stock.OUT_OF_STOCK
    kids = evaluate(info("1460 Boot", v), Query("1460", "12", department="kids"), "s")
    assert kids.status is Stock.IN_STOCK


def test_search_text_adds_department_once():
    assert build_search_text(Query("Dr Martens 1460", "12", "brown", department="women")) == "womens Dr Martens 1460 brown"
    assert build_search_text(Query("womens Dr Martens 1460", "12", department="women")) == "womens Dr Martens 1460"
    assert build_search_text(Query("Dr Martens 1460", "12", department="kids")) == "kids Dr Martens 1460"
