import subprocess
import sys
from pathlib import Path

import pytest

API_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    ("secret", "starts"),
    [
        (None, False),
        ("", False),
        (" " * 40, False),
        ("change-me", False),
        ("fixture-key-1234567890123456789", False),
        ("fixture-key-12345678901234567890", True),
    ],
    ids=["missing", "empty", "blank", "old-default", "31-bytes", "32-bytes"],
)
def test_api_startup_requires_a_jwt_key(tmp_path, secret, starts):
    env = {"PYTHONPATH": str(API_ROOT)}
    if secret is not None:
        env["SECRET_KEY"] = secret
    result = subprocess.run(
        [sys.executable, "-c", "import app.main"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )

    if starts:
        assert result.returncode == 0, result.stderr
    else:
        assert result.returncode != 0
        assert "SECRET_KEY doit fournir au moins 32 octets" in result.stderr
    if secret and secret.strip():
        assert secret not in result.stdout
        assert secret not in result.stderr
