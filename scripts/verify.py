from __future__ import annotations

import subprocess
import sys

COMMANDS: list[list[str]] = [
    [sys.executable, "-m", "ruff", "check", "."],
    [sys.executable, "-m", "ruff", "format", "--check", "."],
    [sys.executable, "-m", "mypy", "src", "solvers", "app", "tests"],
    # Every core: the tests are independent, and one process took over an hour.
    [sys.executable, "-m", "pytest", "-n", "auto"],
    [sys.executable, "-m", "mkdocs", "build", "--strict"],
    [sys.executable, "scripts/check_build_pack.py"],
]


def main() -> None:
    for command in COMMANDS:
        print(f"\n==> {' '.join(command)}")
        subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
