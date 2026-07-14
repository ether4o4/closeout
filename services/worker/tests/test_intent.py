import json

from app.engines.intent import extract_intent, parse_chatgpt_export
from app.models.enums import DecisionStatus


def _export():
    return json.dumps([
        {
            "title": "Notes App architecture",
            "mapping": {
                "n1": {"message": {"author": {"role": "user"}, "content": {"parts": [
                    "Let's go with FastAPI and Postgres for the backend."]}, "create_time": 1}},
                "n2": {"message": {"author": {"role": "assistant"}, "content": {"parts": [
                    "Great, FastAPI works well here."]}, "create_time": 2}},
                "n3": {"message": {"author": {"role": "user"}, "content": {"parts": [
                    "Actually, switch to SQLite for the local mode."]}, "create_time": 3}},
                "n4": {"message": {"author": {"role": "user"}, "content": {"parts": [
                    "Don't use MongoDB, drop that idea."]}, "create_time": 4}},
                "n5": {"message": {"author": {"role": "user"}, "content": {"parts": [
                    "Maybe we could add a mobile companion later?"]}, "create_time": 5}},
            },
        }
    ])


def test_parse_and_order():
    convs = parse_chatgpt_export(_export())
    assert len(convs) == 1
    msgs = convs[0]["messages"]
    assert msgs[0]["text"].startswith("Let's go with")
    assert [m["ts"] for m in msgs] == sorted(m["ts"] for m in msgs)


def test_extract_statuses():
    convs = parse_chatgpt_export(_export())
    items = extract_intent(convs)
    by_status = {}
    for it in items:
        by_status.setdefault(it["status"], []).append(it["statement"])
    assert any("FastAPI" in s for s in by_status.get(DecisionStatus.APPROVED, []))
    assert any("switch to" in s.lower() for s in by_status.get(DecisionStatus.SUPERSEDED, []))
    assert any("MongoDB" in s for s in by_status.get(DecisionStatus.REJECTED, []))
    # A tentative question ("Maybe we could ... ?") is a proposal phrased with
    # uncertainty — either label is acceptable, but it must not be approved.
    proposed_or_uncertain = by_status.get(DecisionStatus.PROPOSED, []) + by_status.get(DecisionStatus.UNCERTAIN, [])
    assert any("mobile companion" in s for s in proposed_or_uncertain)


def test_tech_choices_categorized():
    convs = parse_chatgpt_export(_export())
    items = extract_intent(convs)
    tech = [it for it in items if it["category"] == "tech_choice"]
    assert tech  # FastAPI/Postgres/SQLite/MongoDB should be tech choices


def test_plain_transcript_fallback():
    convs = parse_chatgpt_export("We decided to use React. Let's go with Tailwind for styling.")
    items = extract_intent(convs)
    assert any("Tailwind" in it["statement"] for it in items)
