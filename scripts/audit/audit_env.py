"""Report the active Python interpreter and installed package versions."""

import importlib.metadata
import json
import os
import platform
import sys
from pathlib import Path

PACKAGES = [
    "numpy",
    "pandas",
    "scipy",
    "scikit-learn",
    "matplotlib",
    "pytest",
    "torch",
    "gpytorch",
    "botorch",
    "linear-operator",
    "tqdm",
    "seaborn",
    "torchvision",
    "pymoo",
    "pypdf",
    "pymupdf",
    "pdfplumber",
    "rdkit",
]
OUTPUT_PATH = Path(__file__).resolve().parents[2] / "results" / "audit" / "environment.json"


def installed_version(package: str) -> str | None:
    try:
        return importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        return None


def main() -> None:
    report = {
        "python_version": sys.version,
        "python_executable": sys.executable,
        "conda_environment": os.environ.get("CONDA_DEFAULT_ENV"),
        "platform": platform.platform(),
        "logical_cpu_count": os.cpu_count(),
        "packages": {name: installed_version(name) for name in PACKAGES},
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
