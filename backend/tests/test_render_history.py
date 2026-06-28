from app.games.werewolf.prompts import render_history

_NIGHT = {"seq": 1, "game_id": "g", "ts": "2026-06-27T00:00:00+00:00",
          "type": "game.phase_changed", "payload": {"phase": "night", "round": 1}}
_DAY = {"seq": 2, "game_id": "g", "ts": "2026-06-27T00:05:00+00:00",
        "type": "game.phase_changed", "payload": {"phase": "day_vote", "round": 1}}
_MSG = {"seq": 3, "game_id": "g", "ts": "2026-06-27T00:01:00+00:00",
        "type": "agent.message", "payload": {"agent_id": "aldric", "text": "I trust no one", "channel": "public"}}
_VOTE = {"seq": 4, "game_id": "g", "ts": "2026-06-27T00:06:00+00:00",
         "type": "agent.vote", "payload": {"voter_id": "bram", "target_id": "aldric"}}
_ELIM_VOTE = {"seq": 5, "game_id": "g", "ts": "2026-06-27T00:07:00+00:00",
              "type": "agent.eliminated", "payload": {"agent_id": "aldric", "reason": "voted_out"}}
_ELIM_KILL = {"seq": 6, "game_id": "g", "ts": "2026-06-27T00:08:00+00:00",
              "type": "agent.eliminated", "payload": {"agent_id": "bram", "reason": "killed"}}

_TX = [_NIGHT, _MSG, _DAY, _VOTE, _ELIM_VOTE]


def test_render_history_preserves_message_text_and_speakers():
    out = render_history(_TX)
    assert "I trust no one" in out          # message text preserved (lossless)
    assert "aldric" in out and "bram" in out


def test_render_history_shows_phase_and_round_headers():
    # the agent needs the narrative spine: which phase/round each event belongs to
    out = render_history(_TX)
    assert "Night 1" in out
    assert "Day 1" in out


def test_render_history_renders_vote_out_as_an_outcome_not_just_votes():
    out = render_history(_TX)
    assert "voted out" in out.lower()       # the OUTCOME, so the agent knows aldric is gone


def test_render_history_marks_night_kills():
    out = render_history([_NIGHT, _ELIM_KILL])
    assert "killed" in out.lower()
    assert "bram" in out


def test_render_history_strips_envelope_metadata():
    out = render_history(_TX)
    assert "game_id" not in out
    assert "2026-06-27T00:00:00" not in out  # ts stripped


def test_render_history_empty():
    assert render_history([]) == "(no events yet)"
