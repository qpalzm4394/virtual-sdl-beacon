"""Code, package and input versions recorded with every campaign."""

import hashlib
import platform
import subprocess
from importlib import metadata

import torch

import official_beacon
from virtual_sdl import PHASE1_SCRIPTS, PROJECT_ROOT

PACKAGES = ["torch", "botorch", "gpytorch", "linear_operator", "numpy", "pandas", "scipy"]


def git_output(*arguments: str) -> str:
    command = ["git", "-C", str(PROJECT_ROOT), *arguments]
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()


def source_sha256() -> str:
    digest = hashlib.sha256()
    for path in sorted([*(PROJECT_ROOT / "virtual_sdl").glob("*.py"), *PHASE1_SCRIPTS.glob("*.py")]):
        digest.update(path.relative_to(PROJECT_ROOT).as_posix().encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def describe_environment() -> dict:
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "torch_threads": torch.get_num_threads(),
        "packages": {name: metadata.version(name) for name in PACKAGES},
        "project_commit": git_output("rev-parse", "HEAD"),
        "uncommitted_changes": bool(git_output("status", "--porcelain")),
        "source_sha256": source_sha256(),
        "official_beacon_commit": official_beacon.commit_hash(),
    }
