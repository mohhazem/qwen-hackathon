from app.events import audience as aud


def test_public_visible_to_everyone():
    assert aud.is_visible(aud.PUBLIC, None) is True          # spectator
    assert aud.is_visible(aud.PUBLIC, "alice") is True        # any seat


def test_shared_visible_to_listed_seats_and_spectator():
    a = aud.shared("alice", "bob")
    assert aud.is_visible(a, None) is True                    # spectator sees it
    assert aud.is_visible(a, "alice") is True                 # a listed seat
    assert aud.is_visible(a, "carol") is False                # an unlisted seat


def test_spectator_only_hides_from_players():
    a = aud.spectator_only()
    assert aud.is_visible(a, None) is True                    # spectator (beliefs)
    assert aud.is_visible(a, "alice") is False                # no player


def test_private_to_owner_only_not_spectator():
    a = aud.private_to("alice")
    assert aud.is_visible(a, "alice") is True                 # the owner
    assert aud.is_visible(a, "bob") is False                  # another seat
    assert aud.is_visible(a, None) is False                   # NOT the spectator
