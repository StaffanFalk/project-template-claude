"""project-overview: start a project from the skeleton, or build its overview page.

project-overview init [DIR] --name NAME [--repo-url URL]
project-overview build [--root DIR] [--out FILE]
project-overview task move T-21 doing [--agent NAME] [--root DIR]

`init` is kept for now; a new project is made from template-workflow instead.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from importlib.resources import as_file, files
from pathlib import Path

from project_overview import build, tasks

# Files in the package that cannot carry their real name (dot-files are easily lost).
RENAMES = {"_github": ".github", "_gitignore": ".gitignore"}
TEXT_SUFFIXES = {".md", ".yaml", ".yml", ".toml", ".txt", ""}


def _target(rel: Path) -> Path:
    return Path(*(RENAMES.get(p, p) for p in rel.parts))


def init(dest: Path, name: str, repo_url: str) -> None:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "project"
    values = {
        "{{NAME}}": name,
        "{{SLUG}}": slug,
        "{{REPO_URL}}": repo_url,
        "{{DATE}}": date.today().isoformat(),
    }
    with as_file(files("project_overview") / "skeleton") as skeleton:
        sources = sorted(p for p in skeleton.rglob("*") if p.is_file())
        plan = [(src, dest / _target(src.relative_to(skeleton))) for src in sources]
        clashes = [str(t.relative_to(dest)) for _, t in plan if t.exists()]
        if clashes:
            sys.exit(
                "init: these files exist already, nothing was written:\n  " + "\n  ".join(clashes)
            )
        for src, target in plan:
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.suffix in TEXT_SUFFIXES:
                text = src.read_text()
                for key, value in values.items():
                    text = text.replace(key, value)
                target.write_text(text)
            else:
                target.write_bytes(src.read_bytes())
    print(f"wrote {len(plan)} files to {dest}")
    print("next: read the README, fill in docs/releases.yaml release 1 and docs/pitch.yaml,")
    print("then: uv sync && uv run project-overview build")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="project-overview", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p_init = sub.add_parser("init", help="copy the project skeleton into a directory")
    p_init.add_argument("dir", type=Path, nargs="?", default=Path("."))
    p_init.add_argument("--name", required=True, help="the project's name, e.g. Svampturen")
    p_init.add_argument("--repo-url", default="", help="e.g. https://github.com/owner/repo")
    p_build = sub.add_parser("build", help="build build/overview.html from the project's docs")
    p_build.add_argument("--root", type=Path, default=Path("."))
    p_build.add_argument("--out", type=Path)
    p_task = sub.add_parser("task", help="move a task on the board")
    task_sub = p_task.add_subparsers(dest="task_command", required=True)
    p_move = task_sub.add_parser("move", help="change a task's status, e.g. move T-21 doing")
    p_move.add_argument("ref", help="the task, e.g. T-21")
    p_move.add_argument("status", choices=build.STATUSES)
    p_move.add_argument("--agent", help="who takes it (required for doing)")
    p_move.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args(argv)
    if args.command == "init":
        init(args.dir, args.name, args.repo_url)
    elif args.command == "task":
        tasks.move(args.root, args.ref, args.status, args.agent)
    else:
        build.build(args.root, args.out or args.root / "build/overview.html")


if __name__ == "__main__":
    main()
