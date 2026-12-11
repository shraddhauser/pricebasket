"""Matcher tests, including the three cases required by the build plan."""

from decimal import Decimal

from app.scraping.matcher import Candidate, Quantity, extract_quantity, match_listing, name_score, normalise

MILK_500 = Candidate(1, "Amul Milk 500ml", "Amul", Decimal(500), "ml")
MILK_1L = Candidate(2, "Amul Milk 1L", "Amul", Decimal(1), "l")
SALT = Candidate(3, "Tata Salt 1kg", "Tata", Decimal(1), "kg")
DAL = Candidate(4, "Tata Sampann Toor Dal 1kg", "Tata Sampann", Decimal(1), "kg")
SAFFOLA = Candidate(5, "Saffola Gold Oil 1L", "Saffola", Decimal(1), "l")
ALL = [MILK_500, MILK_1L, SALT, DAL, SAFFOLA]


def test_amul_taaza_matches_amul_milk_500ml():
    result = match_listing("Amul Taaza Toned Milk 500 ml", ALL)
    assert result.decision == "match" and result.product_id == MILK_500.product_id


def test_amul_milk_1l_does_not_match_500ml():
    assert match_listing("Amul Milk 1L", [MILK_500]).decision == "new"
    assert match_listing("Amul Milk 1L", ALL).product_id == MILK_1L.product_id


def test_tata_salt_iodised_matches_tata_salt():
    result = match_listing("Tata Salt Iodised 1kg", ALL)
    assert result.decision == "match" and result.product_id == SALT.product_id


def test_same_brand_same_quantity_picks_the_closer_name():
    assert match_listing("Tata Sampann Unpolished Toor Dal 1 kg", ALL).product_id == DAL.product_id


def test_quantity_units_are_normalised():
    assert extract_quantity("0.5 L") == extract_quantity("500ml") == Quantity(Decimal(500), "ml")
    assert extract_quantity("Aashirvaad Atta 5 Kg") == Quantity(Decimal(5000), "g")
    assert extract_quantity("Amul Milk 1 Litre Pouch") == Quantity(Decimal(1000), "ml")
    assert extract_quantity("Maggi Masala Noodles") is None


def test_normalise_removes_punctuation_and_filler():
    assert normalise("Amul Taaza (500 ml) Fresh Pouch") == "amul taaza 500 ml"
    assert normalise("Lay's Classic") == "lays classic"


def test_brand_must_match():
    assert match_listing("Mother Dairy Toned Milk 500 ml", [MILK_500]).decision == "new"


def test_score_band_70_to_84_needs_review():
    result = match_listing("Saffola Active Oil 1 L", ALL)
    assert 70 <= result.score < 85 and result.decision == "review" and result.product_id == SAFFOLA.product_id


def test_name_score_ignores_quantity_text():
    assert name_score("Amul Milk 500 ml", "Amul Milk 0.5 L") == 100
