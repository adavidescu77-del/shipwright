#!/usr/bin/env python3
"""Build the distributable .skill package (a zip with SKILL.md at the root).

Usage:
  python scripts/build.py [--out DIR]

The archive is deterministic: sorted members, fixed timestamps and permissions,
so rebuilding from the same sources yields the same bytes. After writing the
archive the script extracts it to a temporary folder and runs the built-in
self-test on the extracted copy.
"""
import argparse
import hashlib
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXED_TIME = (2026, 1, 1, 0, 0, 0)


def skill_version():
    text = (ROOT / "scripts/engine.py").read_text(encoding="utf-8")
    m = re.search(r'^SKILL_VERSION = "([^"]+)"', text, re.M)
    if not m:
        raise SystemExit("SKILL_VERSION not found in scripts/engine.py")
    return m.group(1)


def package_members():
    files = [Path("SKILL.md"), Path("scripts/engine.py"),
             Path("templates/decision-request.md")]
    files += sorted(Path("references").glob("*.md"))
    files = sorted(files, key=lambda p: p.as_posix())
    missing = [str(f) for f in files if not (ROOT / f).is_file()]
    if missing:
        raise SystemExit("missing package files: " + ", ".join(missing))
    return files


def build(out_dir):
    version = skill_version()
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / ("shipwright-%s.skill" % version)
    files = package_members()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in files:
            info = zipfile.ZipInfo(rel.as_posix(), date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            info.create_system = 3
            z.writestr(info, (ROOT / rel).read_bytes())
    return target, files


def verify(target):
    with tempfile.TemporaryDirectory() as td:
        with zipfile.ZipFile(target) as z:
            z.extractall(td)
        r = subprocess.run(
            [sys.executable, "-S", str(Path(td) / "scripts/engine.py"), "selftest"],
            capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit("extracted package failed selftest:\n" +
                             (r.stdout + r.stderr)[-2000:])
        lines = (r.stdout or "").strip().splitlines()
        return lines[-1] if lines else "selftest ok"


def main():
    ap = argparse.ArgumentParser(description="Build the Shipwright .skill package")
    ap.add_argument("--out", default=str(ROOT / "dist"),
                    help="output directory (default: dist/)")
    a = ap.parse_args()
    target, files = build(Path(a.out))
    last = verify(target)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    print("built %s (%d files, %d bytes)" % (target, len(files), target.stat().st_size))
    print("sha256: " + digest)
    print("verify: " + last)
    return 0


if __name__ == "__main__":
    sys.exit(main())
