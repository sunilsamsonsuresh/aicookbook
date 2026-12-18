"""Shared test setup: remove the user's real settings before each test.

Without this, a test could pass on a laptop only because a real setting
(for example AICOOKBOOK_FOUNDRY_ENDPOINT) happens to be set there.
"""

import pytest

from aicookbook.settings import SETTING_EXAMPLES


# autouse=True: pytest runs this before every test, with no extra code in the test.
# monkeypatch puts every setting back after the test.
@pytest.fixture(autouse=True)
def remove_real_settings(monkeypatch):
    for name in SETTING_EXAMPLES:
        monkeypatch.delenv(name, raising=False)
