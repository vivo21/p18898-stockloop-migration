import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest  # noqa: E402

import harness  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def stack():
    harness.setup()
    try:
        yield
    finally:
        harness.teardown()
