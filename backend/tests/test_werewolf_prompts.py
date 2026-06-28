from app.games.werewolf import prompts
from app.games.werewolf.beliefs import BeliefState
from app.games.werewolf.observation import ActionSpace, Observation, RosterEntry


def _obs():
    return Observation(
        self_id="casimir", self_role="seer", phase="day_discussion", round=2,
        roster=[RosterEntry(id="aldric", name="Aldric", alive=True),
                RosterEntry(id="casimir", name="Casimir", alive=True)],
        allies=[],
        transcript=[{"type": "agent.message", "payload": {"agent_id": "aldric", "text": "I trust no one", "channel": "public"}}],
    )


def test_temperature_low_for_choices_high_for_talk():
    assert prompts.temperature_for("day_vote") <= 0.4
    assert prompts.temperature_for("seer_check") <= 0.4
    assert prompts.temperature_for("night_kill_vote") <= 0.4
    assert prompts.temperature_for("speak") >= 0.6
    assert prompts.temperature_for("wolf_chat") >= 0.6


def test_build_messages_system_carries_role_persona_and_json_contract():
    msgs = prompts.build_messages(_obs(), ActionSpace(action_type="speak", targets=[], allow_abstain=False),
                                  BeliefState(), persona="paranoid; counts everyone's words")
    assert msgs[0]["role"] == "system" and msgs[1]["role"] == "user"
    system = msgs[0]["content"]
    assert "seer" in system and "paranoid; counts everyone's words" in system
    assert "json" in system.lower()  # DashScope JSON-mode requires the word "json"


def test_build_messages_user_carries_transcript_beliefs_and_legal_targets():
    beliefs = BeliefState(suspicion={"aldric": 0.8}, strategy="press aldric")
    space = ActionSpace(action_type="day_vote", targets=["aldric"], allow_abstain=True)
    user = prompts.build_messages(_obs(), space, beliefs, persona="p")[1]["content"]
    assert "I trust no one" in user          # transcript (working memory)
    assert "aldric" in user                   # legal target listed
    assert "press aldric" in user             # current strategy from beliefs
    assert "day_vote" in user                 # the task / action type


def test_user_prompt_puts_stable_transcript_before_volatile_suffix():
    beliefs = BeliefState(suspicion={"aldric": 0.8}, strategy="press aldric")
    space = ActionSpace(action_type="day_vote", targets=["aldric"], allow_abstain=True)
    user = prompts.build_messages(_obs(), space, beliefs, persona="p")[1]["content"]
    # transcript (stable prefix) must come BEFORE current beliefs + task (volatile suffix)
    assert user.index("I trust no one") < user.index("press aldric")
    assert user.index("I trust no one") < user.index("day_vote")
    # compact: no pretty-printed belief block
    assert "\n  " not in user


def test_user_prompt_marks_dead_players_and_prunes_dead_suspects():
    obs = Observation(
        self_id="casimir", self_role="seer", phase="day_discussion", round=2,
        roster=[RosterEntry(id="aldric", name="Aldric", alive=True),
                RosterEntry(id="bram", name="Bram", alive=False),
                RosterEntry(id="casimir", name="Casimir", alive=True)],
        allies=[],
        transcript=[],
    )
    beliefs = BeliefState(suspicion={"aldric": 0.6, "bram": 0.4})
    space = ActionSpace(action_type="speak", targets=[], allow_abstain=False)
    user = prompts.user_prompt(obs, space, beliefs)
    assert "bram" in user                                  # dead player still named for context...
    assert "0.4" not in user                               # ...but pruned from the suspicion blob
    assert "dead" in user.lower() or "eliminated" in user.lower()
    assert "do not address" in user.lower()                # explicit instruction about the dead


def test_build_messages_werewolf_gets_wolf_faction_guidance():
    wolf_obs = Observation(
        self_id="casimir", self_role="werewolf", phase="day_discussion", round=2,
        roster=[RosterEntry(id="aldric", name="Aldric", alive=True),
                RosterEntry(id="casimir", name="Casimir", alive=True)],
        allies=[],
        transcript=[{"type": "agent.message", "payload": {"agent_id": "aldric", "text": "I trust no one", "channel": "public"}}],
    )
    msgs = prompts.build_messages(
        wolf_obs, ActionSpace(action_type="wolf_chat", targets=[], allow_abstain=False),
        BeliefState(), persona="p")
    system = msgs[0]["content"]
    assert "werewolf" in system.lower()
    assert "deflect suspicion" in system  # wolf-faction guidance, not village
