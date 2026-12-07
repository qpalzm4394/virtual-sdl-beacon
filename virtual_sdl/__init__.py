"""Virtual self-driving laboratory for electrolyte discovery on OEDB computational reference data."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PHASE1_SCRIPTS = PROJECT_ROOT / "scripts" / "phase1"

if str(PHASE1_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(PHASE1_SCRIPTS))

import official_beacon  # noqa: E402

official_beacon.add_to_path()
