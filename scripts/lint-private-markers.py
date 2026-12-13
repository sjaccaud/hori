#!/usr/bin/env python3
"""Private-marker lint — the publication fence.

Why this exists: this artifact was distilled from a living personal
system, and every future commit is a publication candidate. The rule
is one sentence: publish the architecture, not the deployment. No home
paths, no network topology, no machine names — in tracked files, ever.
The lint is the standing version of the one-time scrub, because a
boundary you check once is a boundary you don't have.

Exits nonzero if any tracked file trips a pattern. Runs in CI and
locally: python3 scripts/lint-private-markers.py
"""

from __future__ import annotations

import re
import subprocess
import sys

# operator-specific patterns that must never appear in tracked files
PATTERNS = [
    (r"/home/jacko", "operator home path"),
    (r"\bjacko\b", "operator handle (use example personas like 'alice')"),
    (r"tailf[a-z0-9]*\.ts\.net", "tailnet machine name"),
    (r"\.ts\.net", "tailnet domain"),
    (r"\b192\.168\.\d", "LAN address"),
    (r"\b10\.\d+\.\d+\.\d+", "private network address"),
    (r"/mnt/[48]TB", "operator storage layout"),
    (r"enp7s0", "operator NIC name"),
]

# files allowed to mention these patterns (this linter itself, docs
# explaining the rule)
ALLOWLIST = {
    "scripts/lint-private-markers.py",
}


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, check=True
    ).stdout
    return [line for line in out.splitlines() if line.strip()]


def main() -> int:
    violations = []
    for path in tracked_files():
        if path in ALLOWLIST:
            continue
        try:
            text = open(path, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        for pattern, label in PATTERNS:
            for match in re.finditer(pattern, text):
                line_no = text[: match.start()].count("\n") + 1
                violations.append(f"{path}:{line_no}: {label} ({pattern})")
    if violations:
        print("private markers found in tracked files:")
        for v in violations:
            print(f"  {v}")
        return 1
    print(f"clean: no private markers in {len(tracked_files())} tracked files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
