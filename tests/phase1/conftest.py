import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "phase1"))

import official_beacon  # noqa: E402

official_beacon.add_to_path()
