from __future__ import annotations

from dataclasses import dataclass, field

from ..models import Variant


@dataclass
class ProductInfo:
    """What an extractor learned about one product on a shop."""
    url: str
    title: str
    method: str
    variants: list[Variant] = field(default_factory=list)
    extra_text: str = ""            # brand, colour, tags, handle: extra words used for matching
    available: bool | None = None   # product-level availability when there are no per-size variants
    price: str | None = None
    note: str = ""
