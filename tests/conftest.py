from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixture():
    """Read a captured command output: fixture("df/full.txt").

    Checks are tested on text recorded from real hosts, so no host is needed.
    """

    def read(name: str) -> str:
        return (FIXTURES / name).read_text()

    return read
