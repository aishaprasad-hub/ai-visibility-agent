import pytest

from visibility import config, grader


@pytest.fixture(scope="module")
def brand():
    return config.load_brand("profound")


def test_mention_detected(brand):
    assert grader.brand_mentioned("Profound is an AEO platform.", brand)
    assert grader.brand_mentioned("See tryprofound.com for details", brand)


def test_adjective_profound_is_not_a_mention(brand):
    assert not grader.brand_mentioned("AI search has a profound impact on marketing.", brand)
    assert not grader.brand_mentioned("A profound shift is underway.", brand)


def test_not_shown_when_absent(brand):
    assert grader.position("Try Peec AI or Otterly.AI.", brand) == ("not-shown", None)


def test_position_numbered_list(brand):
    answer = "Top tools:\n1. Peec AI: tracking\n2. **Profound** – enterprise\n3. Otterly.AI: cheap"
    assert grader.position(answer, brand) == ("2nd", 2)


def test_position_beyond_third_is_unranked_but_keeps_rank(brand):
    answer = "\n".join(f"{i}. Tool{i}" for i in range(1, 5)) + "\n5. Profound: late entry"
    assert grader.position(answer, brand) == ("mentioned-unranked", 5)


def test_position_ignores_mentions_in_item_body(brand):
    answer = "1. Scrunch: compared to Profound it is more technical\n2. Peec AI: cheap"
    assert grader.position(answer, brand)[0] == "mentioned-unranked"


def test_position_prose_order(brand):
    assert grader.position("Scrunch is good, but Profound is bigger.", brand) == ("2nd", 2)
    assert grader.position("Profound is a platform.", brand) == ("mentioned-unranked", None)


def test_known_wrong_fact_is_flagged_with_exact_quote(brand):
    acc = grader.accuracy("Profound was founded in 2022 and raised a $100M Series D.", brand)
    quoted = {w["id"]: w["quoted"] for w in acc["wrong"]}
    assert quoted["founded"] == "founded in 2022"
    assert quoted["series_d"] == "$100M Series D"


def test_correct_fact_is_right_not_wrong(brand):
    acc = grader.accuracy("Profound was founded in August 2024 by James Cadwallader and Dylan Babbs.", brand)
    assert not acc["wrong"]
    assert {"founded", "founders"} <= {r["id"] for r in acc["right"]}


def test_pricing_is_unverified_never_wrong(brand):
    acc = grader.accuracy("Profound has a free trial and plans at $99 per month.", brand)
    assert acc["unverified"] and acc["unverified"][0]["status"].startswith("unverified")
    assert not acc["wrong"]


def test_competitors_and_sources(brand):
    g = grader.grade("Profound vs Scrunch. See https://example.com/a for more.", brand, ["https://b.com"])
    assert "Scrunch" in g["competitors_named"]
    assert g["sources_cited"] == ["https://b.com", "https://example.com/a"]


def test_sentiment(brand):
    assert grader.sentiment("Profound is a strong, reliable platform.", brand) == "positive"
    assert grader.sentiment("Profound is expensive and limited.", brand) == "negative"
