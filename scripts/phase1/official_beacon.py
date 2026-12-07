"""Make the unmodified official BEACON package importable without writing into it."""

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
OFFICIAL_ROOT = PROJECT_ROOT / "third_party" / "BEACON"


def add_to_path() -> None:
    sys.dont_write_bytecode = True
    if str(OFFICIAL_ROOT) not in sys.path:
        sys.path.insert(0, str(OFFICIAL_ROOT))


def commit_hash() -> str:
    command = ["git", "-C", str(OFFICIAL_ROOT), "rev-parse", "HEAD"]
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()
