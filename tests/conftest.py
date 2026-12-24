import os

import pytest


def pytest_collection_modifyitems(config, items):
    if os.getenv("RUN_SLOW"):
        return
    skip = pytest.mark.skip(reason="needs Ollama; set RUN_SLOW=1")
    for item in items:
        if "slow" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def _no_server_lookups(monkeypatch, request):
    """Campaigns look up the server version once (vaultguard.preflight.server_info). Offline tests must never reach a
    real server, so that lookup fails here unless a test installs its own fake."""
    if "slow" in request.keywords:
        return

    def refuse(*a, **k):
        raise OSError("network disabled in tests")
    monkeypatch.setattr("vaultguard.preflight.urllib.request.urlopen", refuse)
