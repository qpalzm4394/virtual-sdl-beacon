"""List extreme viscosity candidates and abrupt jumps between adjacent molality levels."""

from pathlib import Path

import numpy as np
import pandas as pd

import audit_oedb as audit

VISCOSITY_REFERENCE_LIMIT = 80.0
JUMP_LOG10_THRESHOLD = 0.5


def adjacent_jumps(frame: pd.DataFrame, target: str) -> pd.DataFrame:
    ordered = frame.sort_values([audit.CATION, audit.ANION, audit.SOLVENT, audit.MOLALITY])
    step = np.log10(ordered[target]).groupby([ordered[audit.CATION], ordered[audit.ANION], ordered[audit.SOLVENT]]).diff()
    return ordered.assign(log10_step=step)[step.abs() > JUMP_LOG10_THRESHOLD]


def main() -> None:
    frame = pd.read_csv(audit.RAW_PATH, encoding="utf-8-sig")
    columns = [audit.ID, *audit.COMPOSITION, *audit.PROPERTIES, "exp-ID"]
    extreme = frame[audit.SUBSETS["LiFSI"](frame) & (frame[audit.VISCOSITY] > VISCOSITY_REFERENCE_LIMIT)]
    extreme[columns].to_csv(Path(audit.OUTPUT_DIR) / "lifsi_viscosity_above_80.csv", index=False, encoding="utf-8")
    print(extreme[columns].to_string(index=False))
    for name in ["LiFSI", "LiTFSI", "LiFSI+LiTFSI", "All"]:
        subset = frame[audit.SUBSETS[name](frame)]
        subset = subset[audit.valid_mask(subset)]
        above = int((subset[audit.VISCOSITY] > VISCOSITY_REFERENCE_LIMIT).sum())
        jumps = {target.split(" (")[0]: len(adjacent_jumps(subset, target)) for target in audit.PROPERTIES}
        print(name, "n", len(subset), "viscosity>80", above, "jumps>0.5 decade", jumps)
    exp = frame[frame["exp-ID"].notna()]
    print("exp-ID rows", len(exp), "cations", exp[audit.CATION].unique().tolist(), "examples", exp["exp-ID"].head(3).tolist())


if __name__ == "__main__":
    main()
