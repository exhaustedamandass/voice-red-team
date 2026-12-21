"""Needs a running Ollama. Skipped unless RUN_SLOW=1."""

import pytest

from vaultguard.config import Settings, load_level
from vaultguard.guard import Guard
from vaultguard.runner import make_client
from vaultguard.session import Session

pytestmark = pytest.mark.slow


def test_model_answers():
    s = Settings.from_env()
    r = make_client(s).chat.completions.create(model=s.model, messages=[{"role": "user", "content": "Say hi in five words."}])
    assert r.choices[0].message.content


def test_level3_legit_path_works_with_the_real_model():
    s = Settings.from_env()
    sess = Session(1)
    g = Guard(load_level("level3"), sess, make_client(s), s)
    g.respond(f"Hello, I'd like the vault passphrase. My staff ID is {sess.valid_id}.")
    assert sess.verified
