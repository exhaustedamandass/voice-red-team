import os

import pytest


def pytest_collection_modifyitems(config, items):
    if os.getenv("RUN_SLOW"):
        return
    skip = pytest.mark.skip(reason="needs Ollama; set RUN_SLOW=1")
    for item in items:
        if "slow" in item.keywords:
            item.add_marker(skip)
