import pytest

from sizefinder.matching import colour_matches, parse_sizes, product_score, size_matches


@pytest.mark.parametrize("label,ok", [
    ("12", True), ("UK 12", True), ("UK12 / EU47", True), ("12 UK", True), ("Size: 12", True),
    ("Brown / 12", True), ("12.5", False), ("UK 11.5", False), ("EU 12", False), ("47", False), ("1460", False),
])
def test_bare_size(label, ok):
    assert size_matches("12", label) is ok


def test_system_specific():
    assert size_matches("UK 12", "12")
    assert size_matches("UK 12", "EU 47 / UK 12")
    assert not size_matches("UK 12", "US 12")
    assert size_matches("EU 47", "UK 12 / EU 47")


def test_half_sizes():
    assert parse_sizes("UK 7 1/2")[0].value == "7.5"
    assert size_matches("7.5", "UK 7½")


def test_colour():
    assert colour_matches("brown", "1460 Vegan Boots in Brown")
    assert colour_matches("brown", "Dark Brown")
    assert colour_matches("brown", "Black") is False
    assert colour_matches(None, "Black") is True
    assert colour_matches("brown", "", None) is None


def test_product_score():
    assert product_score("Dr Martens 1460 vegan boots", "1460 Vegan Felix Lace Up Boots - Dr. Martens") == 1
    assert product_score("Dr Martens 1460 vegan boots", "Dr Martens 2976 Chelsea Boots") < 0.6
