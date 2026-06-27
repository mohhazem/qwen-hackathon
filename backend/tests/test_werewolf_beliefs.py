from app.games.werewolf.beliefs import BeliefState, MAX_KNOWN_FACTS


def test_defaults_are_empty():
    b = BeliefState()
    assert b.suspicion == {} and b.known_facts == [] and b.notes == "" and b.strategy == ""


def test_apply_merges_and_clamps_suspicion():
    b = BeliefState(suspicion={"aldric": 0.3})
    b.apply({"suspicion": {"aldric": 0.9, "bram": 1.5, "casimir": -0.2}})
    assert b.suspicion == {"aldric": 0.9, "bram": 1.0, "casimir": 0.0}  # merged + clamped


def test_apply_replaces_facts_notes_strategy_when_present():
    b = BeliefState(known_facts=["old"], notes="old", strategy="old")
    b.apply({"known_facts": ["checked edda -> villager"], "notes": "n", "strategy": "s"})
    assert b.known_facts == ["checked edda -> villager"]
    assert b.notes == "n" and b.strategy == "s"


def test_apply_ignores_missing_and_malformed_fields():
    b = BeliefState(suspicion={"aldric": 0.4}, notes="keep")
    b.apply({"suspicion": {"aldric": "not-a-number"}, "known_facts": "not-a-list"})
    b.apply("not-a-dict")
    b.apply({})
    assert b.suspicion == {"aldric": 0.4}  # bad value skipped, prior kept
    assert b.known_facts == [] and b.notes == "keep"


def test_known_facts_capped_to_most_recent():
    bs = BeliefState()
    bs.apply({"known_facts": [f"fact-{i}" for i in range(MAX_KNOWN_FACTS + 5)]})
    assert len(bs.known_facts) == MAX_KNOWN_FACTS
    assert bs.known_facts[-1] == f"fact-{MAX_KNOWN_FACTS + 4}"   # newest kept
    assert "fact-0" not in bs.known_facts                        # oldest dropped
