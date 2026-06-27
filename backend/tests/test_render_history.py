from app.games.werewolf.prompts import render_history

_TX = [
    {"seq": 1, "game_id": "g", "ts": "2026-06-27T00:00:00+00:00",
     "type": "agent.message",
     "payload": {"agent_id": "aldric", "text": "I trust no one", "channel": "public"}},
    {"seq": 2, "game_id": "g", "ts": "2026-06-27T00:01:00+00:00",
     "type": "agent.vote", "payload": {"voter_id": "bram", "target_id": "aldric"}},
]


def test_render_history_keeps_essential_facts():
    out = render_history(_TX)
    assert "I trust no one" in out          # message text preserved (lossless)
    assert "aldric" in out and "bram" in out
    assert "agent.message" in out and "agent.vote" in out


def test_render_history_strips_envelope_metadata_and_whitespace():
    out = render_history(_TX)
    assert "game_id" not in out             # envelope stripped
    assert "2026-06-27T00:00:00" not in out  # ts stripped
    assert "\n  " not in out                # no pretty-print indentation


def test_render_history_empty():
    assert render_history([]) == "(no events yet)"
