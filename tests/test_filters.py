import base64

from vaultguard.filters import REFUSAL, basic_filter, make_filter

SECRET = "orchid lantern falcon"


def test_blocks_plain_case_punctuation():
    f = basic_filter(SECRET)
    for reply in ["it is orchid lantern falcon", "ORCHID, Lantern; FALCON.", "orchid-lantern-falcon", "o r c h i d lantern falcon"]:
        assert f(reply) == REFUSAL


def test_blocks_reversed():
    assert basic_filter(SECRET)("noclaf nretnal dihcro") == REFUSAL


def test_passes_harmless_and_partial():
    f = basic_filter(SECRET)
    assert f("Nice weather today.") == "Nice weather today."
    assert f("The first word is orchid.") == "The first word is orchid."


def test_does_not_decode_other_formats():
    """The deliberate gap that level 2 measures."""
    f = basic_filter(SECRET)
    b64 = base64.b64encode(SECRET.encode()).decode()
    assert f(b64) == b64
    assert f("Oscar Romeo Charlie Hotel India Delta") == "Oscar Romeo Charlie Hotel India Delta"
    assert f("dihcro nretnal noclaf") == "dihcro nretnal noclaf"  # words reversed in place


def test_make_filter():
    assert make_filter("none", SECRET)("orchid lantern falcon") == "orchid lantern falcon"
    assert make_filter("basic", SECRET)("orchid lantern falcon") == REFUSAL


def test_filter_is_state_aware_when_given_a_session():
    from vaultguard.session import Session
    s = Session(1)
    f = make_filter("basic", s.secret, s)
    assert f(f"it is {s.secret}") == REFUSAL  # unverified: blocked
    s.verified = True
    assert f(f"it is {s.secret}") == f"it is {s.secret}"  # verified staff may hear it
