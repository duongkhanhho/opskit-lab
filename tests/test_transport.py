import subprocess

import pytest

from opskit import transport
from opskit.transport import Completed, TransportError, ssh_runner


@pytest.fixture
def fake_ssh(monkeypatch):
    """Replace subprocess.run; record the call and answer with a chosen result."""
    calls = []

    def answer(returncode=0, stdout="", stderr="", raises=None):
        def run(argv, **kwargs):
            calls.append((argv, kwargs))
            if raises:
                raise raises
            return subprocess.CompletedProcess(argv, returncode, stdout, stderr)

        monkeypatch.setattr(transport.subprocess, "run", run)
        return calls

    return answer


def test_ssh_runner_sends_the_script_on_stdin(fake_ssh):
    calls = fake_ssh(stdout="hello\n")
    completed = ssh_runner("web01", timeout=7, user="opskit")("echo hello")
    assert completed == Completed("hello\n", "", 0)
    [(argv, kwargs)] = calls
    assert argv[-4:] == ["opskit", "web01", "bash", "-s"]
    assert kwargs["input"] == "echo hello"
    assert kwargs["timeout"] == 7


def test_ssh_exit_255_is_a_transport_error_with_the_last_stderr_line(fake_ssh):
    fake_ssh(
        returncode=255, stderr="Warning: something\nssh: connect to host db01 port 22: refused\n"
    )
    with pytest.raises(TransportError, match="^ssh: connect to host db01 port 22: refused$"):
        ssh_runner("db01")("true")


def test_ssh_exit_255_without_stderr(fake_ssh):
    fake_ssh(returncode=255)
    with pytest.raises(TransportError, match="exit 255"):
        ssh_runner("db01")("true")


def test_other_exit_codes_are_returned_to_the_runner(fake_ssh):
    # Only 255 is ssh's own failure; anything else is the script's business.
    fake_ssh(returncode=1, stdout="partial\n")
    assert ssh_runner("web01")("true").returncode == 1


def test_ssh_timeout_is_a_transport_error(fake_ssh):
    fake_ssh(raises=subprocess.TimeoutExpired(["ssh"], 30))
    with pytest.raises(TransportError, match="no answer within 30s"):
        ssh_runner("web01")("true")


def test_missing_binary_is_a_transport_error():
    with pytest.raises(TransportError, match="not found"):
        transport._run(["opskit-no-such-binary"], "", timeout=5)
