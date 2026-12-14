#!/usr/bin/env python3
"""Build the per-harness fusion skills from the shared core and each harness's own parts.

    python3 build.py            # write skills/<harness>/fusion/
    python3 build.py --check    # exit 1 if skills/ is out of date (for CI and before a commit)

Layout:

    src/core/SKILL.template.md      the protocol every harness shares, with {{part:...}} slots
    src/core/references/            files copied unchanged into every skill
    src/core/scripts/               scripts copied unchanged into every skill
    src/harness/<id>/harness.json   name, compatibility line, keepalive defaults, extra folders
    src/harness/<id>/parts/*.md     the harness's text for each slot, and its verification notes
    skills/<id>/fusion/             the result: one complete, standalone skill per harness

Edit src/, never skills/. Each built skill stands alone: installing it copies one folder.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CORE = ROOT / "src" / "core"
HARNESS_DIR = ROOT / "src" / "harness"
OUT = ROOT / "skills"
VERSION = "0.3.0"
SLOT = re.compile(r"^\{\{part:([a-z-]+)\}\}$", re.MULTILINE)
SKIP = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store")


def harness_ids() -> list[str]:
    return sorted(p.parent.name for p in HARNESS_DIR.glob("*/harness.json"))


def load_harness(harness: str) -> dict:
    return json.loads((HARNESS_DIR / harness / "harness.json").read_text(encoding="utf-8"))


def render_skill_md(harness: str) -> str:
    meta = load_harness(harness)
    parts = HARNESS_DIR / harness / "parts"
    text = (CORE / "SKILL.template.md").read_text(encoding="utf-8")

    def fill(match: re.Match) -> str:
        part = parts / f"{match.group(1)}.md"
        if not part.is_file():
            raise SystemExit(f"{harness}: missing part {part}")
        return part.read_text(encoding="utf-8").strip("\n")

    text = SLOT.sub(fill, text)
    for key, value in (("HARNESS_ID", meta["id"]), ("HARNESS", meta["name"]),
                       ("COMPATIBILITY", meta["compatibility"]), ("VERSION", VERSION)):
        text = text.replace("{{" + key + "}}", value)
    left = re.findall(r"\{\{[^}]*\}\}", text)
    if left:
        raise SystemExit(f"{harness}: unfilled placeholders in SKILL.md: {sorted(set(left))}")
    return text


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def build_one(harness: str, out_root: Path) -> Path:
    meta = load_harness(harness)
    dest = out_root / harness / "fusion"
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    write(dest / "SKILL.md", render_skill_md(harness))
    shutil.copytree(CORE / "references", dest / "references", ignore=SKIP)
    shutil.copy2(HARNESS_DIR / harness / "parts" / "verification.md", dest / "references" / "verification.md")
    shutil.copytree(CORE / "scripts", dest / "scripts", ignore=SKIP)
    for folder in meta.get("copy", []):
        shutil.copytree(HARNESS_DIR / harness / folder, dest / folder, ignore=SKIP)
    # The defaults the scripts fall back on when the skill is used without an installer-written settings.md.
    write(dest / "harness.json", json.dumps({"id": meta["id"], "name": meta["name"], "version": VERSION,
                                             "keepalive": meta["keepalive"]}, indent=2) + "\n")
    return dest


def tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes().replace(b"\r\n", b"\n")
            for p in sorted(root.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="build to a temporary folder and compare with skills/")
    args = parser.parse_args()
    ids = harness_ids()
    if not args.check:
        for harness in ids:
            print(f"built {build_one(harness, OUT).relative_to(ROOT).as_posix()}")
        for stale in (p for p in OUT.iterdir() if p.is_dir() and p.name not in ids):
            print(f"warning: {stale.relative_to(ROOT).as_posix()} has no source under src/harness/")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        for harness in ids:
            build_one(harness, Path(tmp))
        want, have = tree(Path(tmp)), tree(OUT) if OUT.is_dir() else {}
    differing = sorted(k for k in want.keys() | have.keys() if want.get(k) != have.get(k))
    for name in differing:
        state = "missing" if name not in have else "not built from src" if name not in want else "out of date"
        print(f"skills/{name}: {state}")
    print("skills/ is up to date" if not differing else "run: python3 build.py")
    return 1 if differing else 0


if __name__ == "__main__":
    sys.exit(main())
