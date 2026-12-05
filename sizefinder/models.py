from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum


class Stock(str, Enum):
    IN_STOCK = "in_stock"          # the exact size (and colour, if checked) is available
    OUT_OF_STOCK = "out_of_stock"  # size is listed but sold out
    SIZE_NOT_LISTED = "size_not_listed"  # product found, but that size isn't offered
    NOT_FOUND = "not_found"        # page/site doesn't seem to sell this product
    CHECK_YOURSELF = "check_yourself"  # shop refuses automated checks: open the link to look
    UNKNOWN = "unknown"            # couldn't tell (no structured data, ...)
    ERROR = "error"


@dataclass
class Query:
    product: str               # e.g. "Dr Martens 1460 vegan boots"
    size: str                  # e.g. "12" or "UK 12"
    colour: str | None = None  # e.g. "brown"
    country: str = "uk"
    department: str | None = None  # "men", "women", "kids" or None for any


@dataclass
class Candidate:
    """A product page (or shop) found by the Google search step."""
    url: str
    title: str = ""
    source: str = ""           # shop name as Google shows it
    price: str | None = None
    origin: str = ""           # "shopping", "organic" or "immersive"


@dataclass
class Variant:
    """One purchasable option of a product, normalised across shop platforms."""
    size: str | None
    colour: str | None
    available: bool | None
    price: str | None = None
    label: str = ""


@dataclass
class Result:
    url: str
    shop: str
    status: Stock
    title: str = ""
    price: str | None = None
    method: str = ""           # which extractor decided: shopify / json-ld / woocommerce / ai
    detail: str = ""
    colour_confirmed: bool | None = None
    sizes_in_stock: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["status"] = self.status.value
        return d
