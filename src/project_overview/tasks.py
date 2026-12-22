"""Move a task on the board: change its status in docs/roadmap.yaml without touching the rest.

    project-overview task move T-21 doing --agent claude-opus-5-5
    project-overview task move T-21 review
    project-overview task move T-21 done

The file is edited as text, so its comments and layout stay as they are. Moving to doing
sets taken_by; moving to done sets the done date if it has none.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import yaml

from project_overview.build import STATUSES


def _block(lines: list[str], nr: int) -> tuple[int, int]:
    """The first and the end line of the item with this nr (an item starts with '  - ')."""
    starts = [n for n, line in enumerate(lines) if line.startswith("  - ")]
    for k, start in enumerate(starts):
        end = starts[k + 1] if k + 1 < len(starts) else len(lines)
        if any(re.fullmatch(rf"\s+nr: {nr}\s*", line) for line in lines[start:end]) or (
            re.fullmatch(rf"  - nr: {nr}\s*", lines[start])
        ):
            return start, end
    raise SystemExit(f"task: no T-{nr} in docs/roadmap.yaml")


def _set(lines: list[str], start: int, end: int, key: str, value: str, after: str) -> int:
    """Set '    key: value' in the block; a new line goes after the line of `after`.
    Returns the block's new end."""
    pattern = re.compile(rf"(\s+|  - ){key}:")
    for n in range(start, end):
        if pattern.match(lines[n]):
            prefix = lines[n][: lines[n].index(key)]
            lines[n] = f"{prefix}{key}: {value}\n"
            return end
    anchor = next(
        n for n in range(start, end) if re.compile(rf"(\s+|  - ){after}:").match(lines[n])
    )
    lines.insert(anchor + 1, f"    {key}: {value}\n")
    return end + 1


def move(root: Path, ref: str, status: str, agent: str | None = None) -> None:
    if status not in STATUSES:
        raise SystemExit(f"task: unknown status {status!r}; one of {', '.join(STATUSES)}")
    m = re.fullmatch(r"T-?(\d+)", ref.strip(), re.IGNORECASE)
    if not m:
        raise SystemExit(f"task: {ref!r} is not a task number like T-21")
    nr = int(m.group(1))
    path = root / "docs/roadmap.yaml"
    lines = path.read_text().splitlines(keepends=True)
    start, end = _block(lines, nr)
    end = _set(lines, start, end, "status", status, "nr")
    if status == "doing":
        if not agent:
            raise SystemExit("task: say who takes it: --agent <name>")
        end = _set(lines, start, end, "taken_by", agent, "status")
    if status == "done" and not any(re.match(r"\s+done:", x) for x in lines[start:end]):
        end = _set(lines, start, end, "done", f'"{date.today().isoformat()}"', "status")
    text = "".join(lines)
    item = next(i for i in yaml.safe_load(text)["items"] if i.get("nr") == nr)
    if item["status"] != status:
        raise SystemExit(f"task: T-{nr} could not be moved; docs/roadmap.yaml is unchanged")
    path.write_text(text)
    print(f"T-{nr} {item['title']}: {status}" + (f", taken by {agent}" if agent else ""))
