from visibility import alerter


def rec(mentioned=True, label="1st", rank=1, comps=(), sentiment="neutral", wrong=(), q="Q?", provider="openai"):
    return {"question": q, "provider": provider, "grade": {
        "brand_mentioned": mentioned, "position": label, "rank": rank, "sentiment": sentiment,
        "competitors_named": list(comps),
        "accuracy": {"wrong": [{"claim": "fact", "quoted": w} for w in wrong], "right": [], "omitted": [], "unverified": []}}}


def run(*records):
    return {"run_id": "r", "started_at": "2026-12-09T10:00:00+00:00", "records": list(records)}


def types(alerts):
    return [a["type"] for a in alerts]


def test_mention_lost():
    alerts = alerter.evaluate(run(rec(False, "not-shown", None)), run(rec()))
    assert types(alerts) == ["mention_lost"]
    assert (alerts[0]["before"], alerts[0]["after"]) == ("1st", "not-shown")


def test_position_drop_by_two():
    alerts = alerter.evaluate(run(rec(label="3rd", rank=3)), run(rec()))
    assert types(alerts) == ["position_drop"]


def test_position_drop_out_of_top_three():
    alerts = alerter.evaluate(run(rec(label="mentioned-unranked", rank=None)), run(rec(label="3rd", rank=3)))
    assert types(alerts) == ["position_drop"]


def test_one_place_drop_is_not_an_alert():
    assert alerter.evaluate(run(rec(label="2nd", rank=2)), run(rec())) == []


def test_new_competitor_only_when_not_in_baseline():
    alerts = alerter.evaluate(run(rec(comps=["Scrunch", "Peec AI"])), run(rec(comps=["Scrunch"])))
    assert types(alerts) == ["new_competitor"] and alerts[0]["after"] == "Peec AI"


def test_accuracy_alert_needs_no_baseline():
    alerts = alerter.evaluate(run(rec(wrong=["founded in 2022"])), None)
    assert types(alerts) == ["accuracy"]


def test_sentiment_flip():
    alerts = alerter.evaluate(run(rec(sentiment="negative")), run(rec(sentiment="positive")))
    assert types(alerts) == ["sentiment_flip"]


def test_unmatched_question_provider_pairs_are_ignored():
    assert alerter.evaluate(run(rec(False, "not-shown", None, provider="anthropic")), run(rec())) == []


def test_slack_skipped_silently_without_env(monkeypatch):
    monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
    alerter.notify_slack([{"type": "x", "provider": "p", "question": "q", "before": 1, "after": 2}])
