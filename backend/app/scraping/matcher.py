"""Product matcher: decides whether a platform listing is the same product as one of ours.

Four explainable steps:
  1. Normalise  - lowercase, drop punctuation and filler words ("pouch", "pack", "fresh"), collapse spaces.
  2. Quantity   - regex for number + unit (500 ml, 0.5 l, 1kg, 70 g) converted to base units (ml, g),
                  so "0.5 L" and "500ml" become the same.
  3. Compare    - a candidate must have the SAME brand and the SAME base quantity; then
                  rapidfuzz token_set_ratio on the names (without the quantity part).
                  score >= 85 -> match, 70-84 -> needs review, < 70 -> new product.
  4. Remember   - the pipeline stores the decision in product_matches (see pipeline.py).
"""

import re
from dataclasses import dataclass
from decimal import Decimal

from rapidfuzz import fuzz

MATCH_THRESHOLD = 85
REVIEW_THRESHOLD = 70

FILLER_WORDS = {"pouch", "pack", "packet", "fresh", "cup", "bottle", "combo"}

# unit spelling -> (base unit, multiplier)
UNITS = {
    "g": ("g", 1),
    "gm": ("g", 1),
    "gms": ("g", 1),
    "gram": ("g", 1),
    "grams": ("g", 1),
    "kg": ("g", 1000),
    "kgs": ("g", 1000),
    "ml": ("ml", 1),
    "l": ("ml", 1000),
    "ltr": ("ml", 1000),
    "litre": ("ml", 1000),
    "litres": ("ml", 1000),
    "liter": ("ml", 1000),
    "liters": ("ml", 1000),
    "pc": ("pcs", 1),
    "pcs": ("pcs", 1),
    "piece": ("pcs", 1),
    "pieces": ("pcs", 1),
}
QUANTITY_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(" + "|".join(sorted(UNITS, key=len, reverse=True)) + r")\b")


@dataclass(frozen=True)
class Quantity:
    value: Decimal  # in base units
    unit: str  # "g", "ml" or "pcs"


@dataclass
class Candidate:
    """The bits of a product the matcher needs (keeps the matcher free of database code)."""

    product_id: int
    name: str
    brand: str
    quantity_value: Decimal
    quantity_unit: str


@dataclass
class MatchResult:
    product_id: int | None
    score: float
    decision: str  # "match" | "review" | "new"


def normalise(text: str) -> str:
    """'Amul Taaza Toned Milk (500 ml) Pouch' -> 'amul taaza toned milk 500 ml'."""
    text = text.lower().replace("&", " and ")
    text = re.sub(r"[’'`]", "", text)  # "lay's" -> "lays", "haldiram's" -> "haldirams"
    text = re.sub(r"[^a-z0-9.\s]", " ", text)  # other punctuation -> space
    text = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", text)  # keep dots only inside numbers like 0.5
    words = [w for w in text.split() if w not in FILLER_WORDS]
    return " ".join(words)


def extract_quantity(text: str) -> Quantity | None:
    """Find '500 ml', '0.5 L', '1kg', '70 g' and convert to base units."""
    found = QUANTITY_RE.search(normalise(text))
    if not found:
        return None
    base_unit, multiplier = UNITS[found.group(2)]
    return Quantity(value=(Decimal(found.group(1)) * multiplier).normalize(), unit=base_unit)


def product_quantity(value: Decimal, unit: str) -> Quantity:
    base_unit, multiplier = UNITS[unit]
    return Quantity(value=(Decimal(value) * multiplier).normalize(), unit=base_unit)


def strip_quantity(normalised: str) -> str:
    return " ".join(QUANTITY_RE.sub(" ", normalised).split())


def same_brand(listing_norm: str, brand: str) -> bool:
    """Every word of the brand must appear in the listing name ('india gate' in 'india gate basmati rice')."""
    listing_words = set(listing_norm.split())
    return all(word in listing_words for word in normalise(brand).split())


def name_score(listing_name: str, product_name: str) -> float:
    """Fuzzy similarity of the two names with the quantity removed (quantity is compared separately)."""
    a = strip_quantity(normalise(listing_name))
    b = strip_quantity(normalise(product_name))
    return fuzz.token_set_ratio(a, b)


def decide(score: float) -> str:
    if score >= MATCH_THRESHOLD:
        return "match"
    if score >= REVIEW_THRESHOLD:
        return "review"
    return "new"


def match_listing(listing_name: str, candidates: list[Candidate]) -> MatchResult:
    """Find the best candidate for a listing. Brand and quantity are hard rules; the name is fuzzy."""
    listing_norm = normalise(listing_name)
    listing_qty = extract_quantity(listing_name)
    best: tuple[float, float, Candidate] | None = None

    for cand in candidates:
        if listing_qty is None or product_quantity(cand.quantity_value, cand.quantity_unit) != listing_qty:
            continue
        if not same_brand(listing_norm, cand.brand):
            continue
        score = name_score(listing_name, cand.name)
        # tie-break equal scores with a plain ratio, so the closer-worded product wins
        tie_break = fuzz.ratio(strip_quantity(listing_norm), strip_quantity(normalise(cand.name)))
        if best is None or (score, tie_break) > (best[0], best[1]):
            best = (score, tie_break, cand)

    if best is None:
        return MatchResult(product_id=None, score=0.0, decision="new")
    score, _, cand = best
    decision = decide(score)
    return MatchResult(
        product_id=cand.product_id if decision != "new" else None, score=round(score, 2), decision=decision
    )
