"""Build a one-page project overview from the project's own files.

Sources (the only place anything is maintained), relative to the project root:
  overview.toml            the project's name, areas, roles and optional sections
  docs/roadmap.yaml        features, decisions, ideas and their status (T-<nr>)
  docs/issues.yaml         known bugs, limitations and hardware faults (I-<nr>)
  docs/releases.yaml       releases: summary, goal, acceptance test, quality gates
  docs/usecases.yaml       use cases (UC-<nr>), optional; docs/testruns/*.yaml their runs
  docs/decisions/*.md      ADRs (title, date, status from the header)
  docs/architecture.md     Mermaid diagrams, embedded as-is (optional)
  docs/pitch.yaml          copy for the plain-language "About" tab
  docs/users-guide.md      the "Users guide" tab
  docs/developers-guide.md the "Developers guide" tab, optional
  optional (overview.toml [sections]): a data catalogue, container images, Python packages

Output: one self-contained HTML file (default build/overview.html). Mermaid is loaded
from a CDN, so the diagrams need network access; everything else works offline.

    project-overview build [--root .] [--out build/overview.html]
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import tomllib
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import yaml

from project_overview import config
from project_overview import guide as overview_guide
from project_overview import pitch as overview_pitch
from project_overview.assets import asset

# Set by configure() before anything is read or rendered.
ROOT = Path(".")
CFG = config.Config(root=ROOT)

STATUSES = ["done", "review", "doing", "planned", "needs-info", "idea", "dropped"]
STATUS_LABEL = {
    "done": "Done",
    "review": "Review",
    "doing": "In progress",
    "planned": "Planned",
    "needs-info": "Needs info",
    "idea": "Idea",
    "dropped": "Dropped",
}
# The statuses shown in legends (dropped is left out).
LEGEND = ["done", "review", "doing", "planned", "needs-info", "idea"]
# The board has four columns; a column can hold more than one status.
COLUMNS = [
    ("To do", ("planned", "needs-info")),
    ("Doing", ("doing",)),
    ("Review", ("review",)),
    ("Done", ("done",)),
]
# Progress bars count three states: review is still work in progress, needs-info is to do.
PROGRESS = {"review": "doing", "needs-info": "planned"}
SUITED_FOR = {"claude": "Claude", "local": "Local agent"}
# How many done tasks the board shows; older ones are in the changelog (and the search).
DONE_ON_BOARD = 12
AREA_LABEL: dict[str, str] = {}
ISSUE_KINDS = {"bug": "Bug", "limitation": "Limitation", "hardware": "Hardware"}
SEVERITIES = ["high", "medium", "low"]
SEVERITY_LABEL = {"high": "High", "medium": "Medium", "low": "Low"}
ISSUE_STATUSES = ["open", "investigating", "workaround", "fixed", "wontfix"]
ISSUE_STATUS_LABEL = {
    "open": "Open",
    "investigating": "Investigating",
    "workaround": "Workaround",
    "fixed": "Fixed",
    "wontfix": "Won't fix",
}
RESOLVED = {"fixed", "wontfix"}
# Data catalogue statuses, folded into four ordered buckets (first word wins).
CATALOGUE_BUCKETS = ["Available", "Derived", "Planned", "Missing"]
CATALOGUE_FOLD = {
    "Available": "Available",
    "Derived": "Derived",
    "Planned": "Planned",
    "Missing": "Missing",
    "New": "Missing",
}

esc = html.escape


# ── Readers ──────────────────────────────────────────────────────────────────


def next_free_nr(items: list[dict]) -> int:
    return max((i["nr"] for i in items if isinstance(i.get("nr"), int)), default=0) + 1


def _text_list(item: dict, field: str) -> list[str]:
    v = item.get(field, [])
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise SystemExit(f"roadmap: {item['id']} has a {field} that is not a list of text")
    return v


def read_roadmap() -> list[dict]:
    items = yaml.safe_load((ROOT / "docs/roadmap.yaml").read_text()).get("items") or []
    ids = {i["id"] for i in items}
    nrs = [i.get("nr") for i in items]
    for item in items:
        if not isinstance(item.get("nr"), int):
            raise SystemExit(f"roadmap: {item['id']} needs a number nr (T-<nr>)")
        if nrs.count(item["nr"]) > 1:
            raise SystemExit(
                f"roadmap: T-{item['nr']} is used by more than one item ({item['id']} and "
                f"others); give the newest one the next free number, T-{next_free_nr(items)}"
            )
        for field in ("waits_for", "log", "touches", "requires"):
            _text_list(item, field)
        if item.get("status") == "needs-info" and not item.get("waits_for"):
            raise SystemExit(
                f"roadmap: {item['id']} needs info but has no waits_for (the questions)"
            )
        if "suited_for" in item and item["suited_for"] not in SUITED_FOR:
            raise SystemExit(
                f"roadmap: {item['id']} has suited_for {item['suited_for']!r}, "
                f"not one of {', '.join(SUITED_FOR)}"
            )
        if item["status"] not in STATUSES:
            raise SystemExit(f"roadmap: {item['id']} has unknown status {item['status']!r}")
        if item.get("area") not in AREA_LABEL:
            raise SystemExit(
                f"roadmap: {item['id']} has area {item.get('area')!r}, not in overview.toml [areas]"
            )
        for dep in item.get("depends_on", []):
            if dep not in ids:
                raise SystemExit(f"roadmap: {item['id']} depends on unknown id {dep!r}")
        if item["status"] == "done" and not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}", str(item.get("done"))
        ):
            raise SystemExit(f"roadmap: {item['id']} is done but has no done date (YYYY-MM-DD)")
    return items


RELEASE_STATUSES = ["planned", "doing", "done"]
# Time worked outside the release's tasks, in hours (releases.yaml: accounts).
ACCOUNTS = {
    "architecture": "requirements & architecture",
    "issues": "fixing issues",
    "process": "process & tooling",
}


def read_releases(items: list[dict]) -> tuple[list[dict], list[str]]:
    data = yaml.safe_load((ROOT / "docs/releases.yaml").read_text())
    releases, gates = data.get("releases") or [], data.get("quality_gates") or []
    nrs = {r["nr"] for r in releases}
    for r in releases:
        if r["status"] not in RELEASE_STATUSES:
            raise SystemExit(f"releases: release {r['nr']} has unknown status {r['status']!r}")
        if r["status"] == "done" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(r.get("done"))):
            raise SystemExit(f"releases: release {r['nr']} is done but has no done date")
        for k, v in (r.get("accounts") or {}).items():
            if k not in ACCOUNTS:
                raise SystemExit(f"releases: release {r['nr']} has unknown account {k!r}")
            if not isinstance(v, (int, float)) or v < 0:
                raise SystemExit(f"releases: release {r['nr']}: account {k} is not hours (>= 0)")
    current = {r["nr"] for r in releases if r["status"] == "doing"}
    for i in items:
        if "release" in i and i["release"] not in nrs:
            raise SystemExit(f"roadmap: {i['id']} is in unknown release {i['release']!r}")
        dod = i.get("dod", [])
        if not isinstance(dod, list) or not all(isinstance(d, str) for d in dod):
            raise SystemExit(f"roadmap: {i['id']} has a dod that is not a list of text")
        if i.get("release") in current and i["status"] != "dropped" and not dod:
            raise SystemExit(f"roadmap: {i['id']} is in the current release but has no dod")
        for field in ("estimate", "spent", "owner_time"):
            v = i.get(field)
            if v is not None and (not isinstance(v, (int, float)) or v < 0):
                raise SystemExit(f"roadmap: {i['id']} has a {field} that is not hours (>= 0)")
        if i.get("release") in current and i["status"] != "dropped" and "estimate" not in i:
            raise SystemExit(f"roadmap: {i['id']} is in the current release but has no estimate")
    return releases, gates


def hours(x: float) -> str:
    return f"{x:.1f}".rstrip("0").rstrip(".") + " h"


def effort(i: dict) -> str:
    """'≈ 6 h' on a card, plus the time spent and the owner's own time when they are known."""
    if "estimate" not in i:
        return ""
    spent = f" · {hours(i['spent'])} spent" if "spent" in i else ""
    owner = f" · owner {hours(i['owner_time'])}" if "owner_time" in i else ""
    return (
        f'<span class="est" title="Estimated hands-on hours">≈ {hours(i["estimate"])}'
        f"{spent}{owner}</span>"
    )


def progress_block(members: list[dict], accounts: dict | None = None) -> str:
    """'Progress' for the current release: tasks by count and estimated work in hours,
    two bars on one scale of status colours with one legend."""
    live = [
        {**i, "status": PROGRESS.get(i["status"], i["status"])}
        for i in members
        if i["status"] != "dropped"
    ]
    counts = Counter(i["status"] for i in live)
    total_n = len(live)

    def bar(values: dict[str, float]) -> str:
        return "".join(
            f'<span class="seg s-{k}" style="flex:{v}" title="{STATUS_LABEL[k]}"></span>'
            for k, v in values.items()
            if v
        )

    rows = [
        (
            "Tasks",
            bar({k: counts[k] for k in ("done", "doing", "planned")}),
            f"<b>{counts['done']} of {total_n} done</b> · {counts['doing']} in progress",
        )
    ]
    est = [i for i in live if "estimate" in i]
    total = sum(i["estimate"] for i in est)
    calib = ""
    if total:
        done = sum(i["estimate"] for i in est if i["status"] == "done")
        doing = sum(i["estimate"] for i in est if i["status"] == "doing")
        rows.append(
            (
                "Work",
                bar({"done": done, "doing": doing, "planned": total - done - doing}),
                f"<b>{hours(done)} of {hours(total)} ({round(100 * done / total)} %)</b>"
                f" · {hours(total - done)} left",
            )
        )
        measured = [i for i in est if i["status"] == "done" and "spent" in i]
        if measured:
            e = sum(i["estimate"] for i in measured)
            sp = sum(i["spent"] for i in measured)
            calib = (
                f'<p class="pnote">Estimates hold so far? Done tasks with a measured time took '
                f"{hours(sp)} against {hours(e)} estimated ({round(100 * sp / e)} %).</p>"
            )
    worked = ""
    on_tasks = sum(i.get("spent", 0) for i in live)
    accounts = accounts or {}
    if on_tasks or accounts:
        parts = [f"tasks {hours(on_tasks)}"] + [
            f"{ACCOUNTS[k]} {hours(v)}" for k, v in accounts.items() if v
        ]
        worked = (
            f'<p class="pnote">Time worked: <b>{hours(on_tasks + sum(accounts.values()))}</b>'
            f" ({', '.join(parts)}).</p>"
        )
    body = "".join(
        f'<span class="plab">{label}</span><div class="pbar">{segs}</div>'
        f'<span class="pval">{value}</span>'
        for label, segs, value in rows
    )
    keys = "".join(
        f'<span class="key"><span class="sw s-{k}"></span>{lab}</span>'
        for k, lab in (("done", "Done"), ("doing", "In progress"), ("planned", "To do"))
    )
    return f"""<div class="progress"><h4>Progress</h4>
<div class="pgrid">{body}</div>
<div class="legend">{keys} <span class="key">· Work = estimated hands-on hours</span></div>
{calib}{worked}</div>"""


def dod_checks(i: dict) -> list[tuple[bool, str]]:
    """Definition of Done lines as (met, text); "[x] " at the start marks a met check."""
    return [(d.startswith("[x] "), d.removeprefix("[x] ")) for d in i.get("dod", [])]


def dod_list(i: dict) -> str:
    checks = dod_checks(i)
    if not checks:
        return ""
    met = sum(m for m, _ in checks)
    rows = "".join(f'<li class="{"met" if m else ""}">{esc(t)}</li>' for m, t in checks)
    return (
        f'<details class="dod"><summary>Definition of Done · {met}/{len(checks)}</summary>'
        f"<ul>{rows}</ul></details>"
    )


def resolve_ref(ref: str, items: list[dict]) -> dict | None:
    """An item by its id or its T-<nr>."""
    for i in items:
        if ref in (i["id"], task_ref(i)):
            return i
    return None


def release_order(r: dict, members: list[dict]) -> list[dict]:
    """The release's members: first as listed in its `order`, then the rest by dependencies."""
    listed: list[dict] = []
    for ref in r.get("order", []):
        i = resolve_ref(str(ref), members)
        if i is None:
            raise SystemExit(f"releases: release {r['nr']} orders {ref!r}, not in the release")
        if i not in listed:
            listed.append(i)
    pos = {i["id"]: n for n, i in enumerate(listed)}
    for i in listed:
        for dep in i.get("depends_on", []):
            if dep in pos and pos[dep] > pos[i["id"]]:
                print(
                    f"warning: release {r['nr']} order puts {task_ref(i)} {i['id']} before "
                    f"{dep}, which it depends on"
                )
    by_id = {i["id"]: i for i in members}
    depth: dict[str, int] = {}

    def level(i: dict) -> int:
        if i["id"] not in depth:
            depth[i["id"]] = 0
            deps = [by_id[d] for d in i.get("depends_on", []) if d in by_id]
            depth[i["id"]] = 1 + max((level(d) for d in deps), default=-1)
        return depth[i["id"]]

    file_order = {i["id"]: n for n, i in enumerate(members)}
    rest = sorted(
        (i for i in members if i["id"] not in pos),
        key=lambda i: (level(i), file_order[i["id"]]),
    )
    return listed + rest


def waits_on_owner(i: dict) -> bool:
    """An open task with questions or a step for the owner in waits_for: needs-info, or for
    example a review task that waits for a test only the owner can make."""
    return bool(i.get("waits_for")) and i["status"] not in ("done", "dropped")


def waits_for(i: dict, all_by_id: dict[str, dict]) -> str:
    deps = [all_by_id[d] for d in i.get("depends_on", []) if d in all_by_id]
    if i["status"] == "done":
        return ""
    open_deps = [d for d in deps if d["status"] != "done"]
    # "Can start" only means nothing blocks it; it is shown in To do only.
    can_start = not open_deps and i["status"] == "planned"
    asks = (
        f'<span class="asks" title="{esc(" · ".join(i["waits_for"]))}">Waits for you</span>'
        if waits_on_owner(i)
        else ""
    )
    ready = '<span class="ready">Can start</span>' if can_start else ""
    ready += asks
    if not deps:
        return f'<div class="waits">{ready}</div>' if ready else ""
    refs = " · ".join(
        f'<a href="#item-{esc(d["id"])}" title="{esc(d["title"])}"'
        + (' class="met">' if d["status"] == "done" else ">")
        + task_ref(d)
        + (" ✓" if d["status"] == "done" else "")
        + "</a>"
        for d in deps
    )
    return f'<div class="waits">{ready}Waits for: {refs}</div>'


def text_or_list(heading: str, value: str | list[str] | None) -> str:
    if not value:
        return ""
    if isinstance(value, str):
        return f"<h4>{esc(heading)}</h4><p>{esc(value)}</p>"
    rows = "".join(f"<li>{esc(v)}</li>" for v in value)
    return f'<h4>{esc(heading)}</h4><ul class="rel-list">{rows}</ul>'


def release_board(r: dict, members: list[dict], all_items: list[dict]) -> str:
    """To do / Doing / Review / Done for one release, in the release's order."""
    all_by_id = {i["id"]: i for i in all_items}
    members = release_order(r, members)
    cols = []
    for label, statuses in COLUMNS:
        s = statuses[0]
        cards = [i for i in members if i["status"] in statuses]
        body = "".join(
            f'<div class="rcard"><a class="t" href="#item-{esc(i["id"])}">{esc(i["title"])}</a>'
            f'<div class="meta"><span class="tag">{esc(AREA_LABEL.get(i["area"], i["area"]))}'
            f'</span><span class="rid"><b>{task_ref(i)}</b> · {esc(i["id"])}</span>'
            f"{effort(i)}{taken_by(i)}</div>"
            f"{waits_for(i, all_by_id)}{dod_list(i)}</div>"
            for i in cards
        )
        cols.append(
            f'<div class="rcol"><h4><span class="pill s-{s}">{label}</span> '
            f'<span class="n">{len(cards)}</span></h4>'
            f"{body or '<p class="empty">Nothing here.</p>'}</div>"
        )
    return f'<div class="rboard">{"".join(cols)}</div>'


def read_issues(roadmap_ids: set[str]) -> list[dict]:
    issues = yaml.safe_load((ROOT / "docs/issues.yaml").read_text()).get("issues") or []
    ids = [i["id"] for i in issues]
    nrs = [i.get("nr") for i in issues]
    known = roadmap_ids | set(ids)
    date_re = r"\d{4}-\d{2}-\d{2}"
    for i in issues:
        where = f"issues: {i['id']}"
        if ids.count(i["id"]) > 1:
            raise SystemExit(f"{where} is listed more than once")
        if not isinstance(i.get("nr"), int) or i["nr"] < 1:
            raise SystemExit(f"{where} has no nr (a positive whole number)")
        if nrs.count(i["nr"]) > 1:
            raise SystemExit(f"{where}: nr {i['nr']} is used by more than one issue")
        for field, allowed in (
            ("kind", ISSUE_KINDS),
            ("area", AREA_LABEL),
            ("severity", SEVERITIES),
            ("status", ISSUE_STATUSES),
        ):
            if i.get(field) not in allowed:
                raise SystemExit(f"{where} has unknown {field} {i.get(field)!r}")
        if not re.fullmatch(date_re, str(i.get("found"))):
            raise SystemExit(f"{where} has no found date (YYYY-MM-DD)")
        if "spent" in i and (not isinstance(i["spent"], (int, float)) or i["spent"] < 0):
            raise SystemExit(f"{where} has a spent that is not hours (>= 0)")
        if i["status"] in RESOLVED and not re.fullmatch(date_re, str(i.get("resolved"))):
            raise SystemExit(f"{where} is {i['status']} but has no resolved date (YYYY-MM-DD)")
        for ref in i.get("related", []):
            if ref not in known:
                raise SystemExit(f"{where} refers to unknown id {ref!r}")
    return issues


UC_ROLES: dict[str, str] = {}
UC_STATUSES = {"available": "Available", "planned": "Planned", "idea": "Idea"}
UC_KINDS = {"manual": "Manual", "scripted": "Scripted", "destructive": "Destructive"}
RESULTS = {"pass": "Pass", "fail": "Fail", "blocked": "Blocked", "skipped": "Skipped"}


def uc_ref(u: dict) -> str:
    return f"UC-{u['nr']}"


def read_usecases(roadmap_ids: set[str]) -> list[dict]:
    path = ROOT / "docs/usecases.yaml"
    if not path.exists():
        return []
    ucs = yaml.safe_load(path.read_text()).get("usecases") or []
    headings = {
        "guide": set(overview_guide.headings(ROOT, overview_guide.USERS)),
        "dev_guide": set(overview_guide.headings(ROOT, overview_guide.DEVELOPERS)),
    }
    ids = [u["id"] for u in ucs]
    nrs = [u.get("nr") for u in ucs]
    for u in ucs:
        where = f"usecases: {u['id']}"
        if ids.count(u["id"]) > 1:
            raise SystemExit(f"{where} is listed more than once")
        if not isinstance(u.get("nr"), int) or u["nr"] < 1 or nrs.count(u["nr"]) > 1:
            raise SystemExit(f"{where} needs a unique nr (a positive whole number)")
        for field, allowed in (("role", UC_ROLES), ("status", UC_STATUSES), ("kind", UC_KINDS)):
            if u.get(field) not in allowed:
                raise SystemExit(f"{where} has unknown {field} {u.get(field)!r}")
        if u["status"] == "available":
            if not (u.get("guide") or u.get("dev_guide")):
                raise SystemExit(f"{where} is available but has no guide or dev_guide heading")
            if not u.get("expected"):
                raise SystemExit(f"{where} is available but has no expected result")
        for field, known in headings.items():
            if u.get(field) and u[field] not in known:
                raise SystemExit(f"{where}: {field} heading {u[field]!r} is not in the guide")
        if u["status"] == "planned" and not u.get("realized_by"):
            raise SystemExit(f"{where} is planned but has no realized_by")
        for ref in u.get("realized_by", []):
            if ref not in roadmap_ids:
                raise SystemExit(f"{where} is realized by unknown roadmap id {ref!r}")
    return ucs


def read_testruns(ucs: list[dict], issue_refs: set[str]) -> list[dict]:
    """Every docs/testruns/<date>.yaml, oldest first."""
    by_ref = {uc_ref(u): u for u in ucs}
    runs = []
    for f in sorted((ROOT / "docs/testruns").glob("*.yaml")):
        run = yaml.safe_load(f.read_text())
        where = f"testruns: {f.name}"
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(run.get("date"))):
            raise SystemExit(f"{where} has no date (YYYY-MM-DD)")
        for r in run.get("results", []):
            if r.get("uc") not in by_ref:
                raise SystemExit(f"{where} refers to unknown use case {r.get('uc')!r}")
            if r.get("result") not in RESULTS:
                raise SystemExit(f"{where}: {r['uc']} has unknown result {r.get('result')!r}")
            for i in r.get("issues", []):
                if i not in issue_refs:
                    raise SystemExit(f"{where}: {r['uc']} refers to unknown issue {i!r}")
        run["file"] = f.name
        runs.append(run)
    return runs


def read_catalogue() -> list[dict]:
    """Rows of every 5-column table in the data catalogue (optional), tagged with the section.

    Columns: data, path/name, unit, source, status (Available, Derived, Planned, Missing, New).
    """
    if not CFG.catalogue:
        return []
    rows, section = [], ""
    for line in (ROOT / CFG.catalogue).read_text().splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
        elif line.startswith("|") and not line.startswith("|---") and section:
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) != 5 or cells[0] == "Data":
                continue
            data, path, unit, source, status = cells
            first = re.split(r"[\s/(?]", status, maxsplit=1)[0]
            rows.append(
                {
                    "section": section,
                    "data": data,
                    "unit": unit,
                    "source": source,
                    "status": status,
                    "bucket": CATALOGUE_FOLD.get(first, "Missing"),
                    "paths": re.findall(r"`([^`]+)`", path),
                    "path_text": path,
                }
            )
    return rows


def read_adrs() -> list[dict]:
    adrs = []
    for f in sorted((ROOT / "docs/decisions").glob("*.md")):
        if f.name.startswith("0000"):  # the ADR template
            continue
        text = f.read_text()
        title = text.splitlines()[0].lstrip("# ").strip()
        m = re.search(r"Date:\s*([\d-]+)\s*·\s*Status:\s*(\w+)", text)
        adrs.append(
            {
                "number": f.name[:4],
                "title": title,
                "file": f"docs/decisions/{f.name}",
                "date": m.group(1) if m else "",
                "status": m.group(2) if m else "",
                "amended": "## Amendment" in text,
            }
        )
    return adrs


def read_mermaid() -> list[tuple[str, str]]:
    """(heading, diagram) for each ```mermaid block in docs/architecture.md."""
    path = ROOT / "docs/architecture.md"
    if not path.exists():
        return []
    out, heading = [], ""
    for block in re.split(r"(?m)^(## .*)$", path.read_text()):
        if block.startswith("## "):
            heading = block[3:].strip()
        for diagram in re.findall(r"```mermaid\n(.*?)```", block, re.S):
            out.append((heading, diagram))
    return out


def read_stack() -> tuple[list[tuple[str, str]], list[tuple[str, str, list[str]]]]:
    """Container images and Python packages, if overview.toml [sections] names where."""
    images = []
    for f in sorted(ROOT.glob(CFG.images)) if CFG.images else []:
        for m in re.finditer(r"image:\s*(\S+)", f.read_text()):
            images.append((f.stem, m.group(1)))
    members = []
    for f in sorted(ROOT.glob(CFG.packages)) if CFG.packages else []:
        project = tomllib.loads(f.read_text()).get("project")
        if project:
            members.append((f.parent.parent.name, project["name"], project.get("dependencies", [])))
    return images, members


def git_revision() -> str:
    try:
        return subprocess.run(
            ["git", "-C", str(ROOT), "log", "-1", "--format=%h · %ci"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown revision"


# ── Rendering helpers ────────────────────────────────────────────────────────


def pill(status: str) -> str:
    return f'<span class="pill s-{status}">{esc(STATUS_LABEL[status])}</span>'


def stacked_bar(counts: Counter, order: list[str], css: str, labels: dict[str, str]) -> str:
    total = sum(counts.values()) or 1
    segs = "".join(
        f'<span class="seg {css}-{k}" style="flex:{counts[k]}" '
        f'title="{esc(labels[k])}: {counts[k]} of {total}"></span>'
        for k in order
        if counts[k]
    )
    return f'<div class="bar">{segs}</div>'


def legend(order: list[str], css: str, labels: dict[str, str]) -> str:
    keys = "".join(
        f'<span class="key"><span class="sw {css}-{k}"></span>{esc(labels[k])}</span>'
        for k in order
    )
    return f'<div class="legend">{keys}</div>'


def mermaid_id(item_id: str) -> str:
    return item_id.replace("-", "_")


# ── Sections ─────────────────────────────────────────────────────────────────


def section_summary(items: list[dict], rows: list[dict], issues: list[dict]) -> str:
    counts = Counter(i["status"] for i in items)
    unresolved = [i for i in issues if i["status"] not in RESOLVED]
    high = sum(1 for i in unresolved if i["severity"] == "high")
    tiles = "".join(
        f'<div class="tile"><div class="num">{counts[s]}</div>{pill(s)}</div>'
        for s in STATUSES
        if counts[s] or s not in ("review", "needs-info", "dropped")
    )
    by_area: dict[str, Counter] = defaultdict(Counter)
    for i in items:
        by_area[i["area"]][i["status"]] += 1
    area_rows = "".join(
        f"<tr><th>{esc(AREA_LABEL.get(a, a))}</th>"
        f'<td class="barcell">{stacked_bar(c, STATUSES, "s", STATUS_LABEL)}</td>'
        f'<td class="n">{c["done"]}/{sum(c.values())}</td></tr>'
        for a, c in sorted(by_area.items(), key=lambda kv: list(AREA_LABEL).index(kv[0]))
    )
    in_place = sum(1 for r in rows if r["bucket"] == "Available")
    data_tile = (
        f'<div class="tile"><div class="num">{in_place}<span class="of">/{len(rows)}</span></div>'
        f'<span class="sub">{esc(CFG.catalogue_label)} {esc(CFG.catalogue_available)}</span></div>'
        if rows
        else ""
    )
    return f"""
<section id="overview"><h2>Overview</h2>
<div class="tiles">{tiles}
  {data_tile}
  <a class="tile tile-link" href="#issues"><div class="num">{len(unresolved)}</div>
  <span class="sub">known issues{f", {high} high" if high else ""}</span></a>
</div>
<h3>Progress by area</h3>
{legend(LEGEND, "s", STATUS_LABEL)}
<table class="areas">{area_rows}</table>
</section>"""


MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def short_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {MONTHS[d.month - 1]}"


def done_items(items: list[dict]) -> list[dict]:
    """Completed items, newest first (ties keep roadmap order)."""
    return sorted(
        (i for i in items if i["status"] == "done"), key=lambda i: i["done"], reverse=True
    )


def section_changelog(items: list[dict]) -> str:
    weeks: dict[tuple[int, int], list[dict]] = {}
    for i in done_items(items):
        iso = date.fromisoformat(i["done"]).isocalendar()
        weeks.setdefault((iso.year, iso.week), []).append(i)
    groups = []
    for (year, week), members in weeks.items():
        monday = date.fromisocalendar(year, week, 1)
        sunday = date.fromisocalendar(year, week, 7)
        rows = "".join(
            f'<li data-done="{esc(i["done"])}"{' class="ms"' if i.get("milestone") else ""}>'
            f'<span class="cl-date">{short_date(i["done"])}</span>'
            f'<span class="cl-title"><a href="#item-{esc(i["id"])}">{esc(i["title"])}</a>'
            '<span class="cl-new">New</span></span>'
            '<span class="cl-tags">'
            + ('<span class="tag ms">★ Milestone</span>' if i.get("milestone") else "")
            + f'<span class="tag">{esc(AREA_LABEL.get(i["area"], i["area"]))}</span>'
            + ('<span class="tag dec">Decision</span>' if i["kind"] == "decision" else "")
            + "</span></li>"
            for i in members
        )
        groups.append(
            f'<div class="cl-week"><h3>Week {week} <span class="n">'
            f"{short_date(monday.isoformat())}–{short_date(sunday.isoformat())}</span></h3>"
            f'<ol class="cl">{rows}</ol></div>'
        )
    return f"""
<section id="changes"><h2>Changes</h2>
<p class="lead">What has been finished, week by week. Built from the <code>done</code> dates in
the roadmap.</p>
<p class="cl-note" id="cl-note" hidden></p>
{"".join(groups)}
</section>"""


def section_releases(
    releases: list[dict], gates: list[str], items: list[dict], issues: list[dict]
) -> str:
    blocking = [
        i for i in issues if i["status"] not in RESOLVED and i["severity"] in ("high", "medium")
    ]
    gate_list = "".join(f"<li>{esc(g)}</li>" for g in gates)
    blockers = (
        '<p class="rel-block">Blocking the issues gate: '
        + ", ".join(
            f'<a href="#issue-{esc(i["id"])}">{esc(issue_ref(i))}</a> {esc(i["title"])}'
            for i in blocking
        )
        + "</p>"
        if blocking
        else '<p class="rel-ok">No open medium or high issues.</p>'
    )
    blocks = []
    for r in releases:
        members = [i for i in items if i.get("release") == r["nr"]]
        counts = Counter(i["status"] for i in members)
        done = counts["done"]
        rows = "".join(
            f'<li><a href="#item-{esc(i["id"])}">{esc(i["title"])}</a> {pill(i["status"])}</li>'
            for i in sorted(members, key=lambda i: STATUSES.index(i["status"]))
        )
        when = f" · done {esc(r['done'])}" if r.get("done") else ""
        status = {"planned": "Planned", "doing": "In progress", "done": "Done"}[r["status"]]
        current = r["status"] == "doing"
        # Every release not yet done gets a board, a planned one too, so that its order and
        # tasks can be seen while it is prepared; a done release keeps its short list.
        empty = '<li class="empty">No items yet.</li>'
        items_block = (
            release_board(r, members, items)
            if r["status"] != "done"
            else f'<ul class="rel-items">{rows or empty}</ul>'
        )
        progress = (
            progress_block(members, r.get("accounts"))
            if current
            else stacked_bar(counts, STATUSES, "s", STATUS_LABEL)
        )
        blocks.append(f"""
<div class="rel" id="release-{r["nr"]}">
<h3>Release {r["nr"]} – {esc(r["name"])} <span class="pill s-{r["status"]}">{status}</span>
<span class="n">{"" if current else f"{done}/{len(members)} items done"}{when}</span></h3>
{progress}
{f'<p class="rel-sum">{esc(r["summary"])}</p>' if r.get("summary") else ""}
<details class="rel-more"><summary>Goal, scope and acceptance test in full</summary>
<h4>Goal</h4><p>{esc(r["goal"])}</p>
{text_or_list("Scope", r.get("scope"))}
{text_or_list("What you need", r.get("requires"))}
{text_or_list("Acceptance test", r["acceptance"])}
{f'<p class="note">{esc(r["note"])}</p>' if r.get("note") else ""}
</details>
{blockers if current else ""}
{items_block}
</div>""")
    unscheduled = sum(
        1 for i in items if "release" not in i and i["status"] not in ("done", "dropped")
    )
    return f"""
<section id="releases"><h2>Releases</h2>
<p class="lead">A release is a goal, not a date. It is done when all its items are done, the
quality gates hold and the acceptance test has passed; then it is tagged in git. New ideas
join no release until they are pulled in: {unscheduled} open items are not scheduled.
From <code>docs/releases.yaml</code> and the <code>release</code> field in the roadmap.
Every release not yet done has a board. To do is in priority order (the release's
<code>order</code>), but it is a suggestion: anything marked <b>Can start</b> waits for no
other task and can be picked up whenever it suits.</p>
{"".join(blocks)}
<details><summary>Quality gates (every release)</summary>
<ol class="gates">{gate_list}</ol></details>
</section>"""


def section_board(items: list[dict]) -> str:
    """Four columns (To do, Doing, Review, Done), ideas in a list below, dropped tasks folded.

    Cards are short; the rest of a task is shown when it is clicked. The search covers every
    task, done, idea and dropped ones too, in every field.
    """
    cols = []
    for label, statuses in COLUMNS:
        cards = [i for i in items if i["status"] in statuses]
        more = ""
        if "done" in statuses:
            cards.sort(key=lambda i: str(i.get("done")), reverse=True)
            if len(cards) > DONE_ON_BOARD:
                more = (
                    f'<p class="empty">{len(cards) - DONE_ON_BOARD} older ones are in the '
                    "changelog; the search finds them too.</p>"
                )
            shown = cards[:DONE_ON_BOARD]
            hidden = cards[DONE_ON_BOARD:]
        else:
            shown, hidden = cards, []
        body = "".join(card(i) for i in shown) + "".join(card(i, hidden=True) for i in hidden)
        cols.append(
            f'<div class="col"><h3><span class="pill s-{statuses[0]}">{esc(label)}</span> '
            f'<span class="n">{len(cards)}</span></h3>'
            f"{body or '<p class="empty">Nothing here.</p>'}{more}</div>"
        )
    ideas = [i for i in items if i["status"] == "idea"]
    dropped = [i for i in items if i["status"] == "dropped"]
    waiting = sum(1 for i in items if waits_on_owner(i))
    idea_list = (
        f'<h3>{pill("idea")} Ideas <span class="n">{len(ideas)}</span></h3>'
        f'<div class="ideas">{"".join(card(i) for i in ideas)}</div>'
        if ideas
        else ""
    )
    dropped_list = (
        f'<details class="dropped"><summary>Dropped ({len(dropped)})</summary>'
        f'<div class="ideas">{"".join(card(i) for i in dropped)}</div></details>'
        if dropped
        else ""
    )
    return f"""<section id="board"><h2>Board</h2>
<p class="lead">Click a card for the rest of the task. Ideas are not decided yet, so they are
listed below the board; dropped tasks are kept, with the reason, in a folded list.</p>
<div class="board-bar"><input type="search" id="board-search" placeholder="Search every task"
aria-label="Search every task">
<label><input type="checkbox" id="board-waiting"> Only what waits for the owner
({waiting})</label><span class="n" id="board-hits"></span></div>
<div class="board">{"".join(cols)}</div>
{idea_list}{dropped_list}</section>"""


def taken_by(i: dict) -> str:
    if i["status"] == "doing" and i.get("taken_by"):
        return f'<span class="tag who" title="Taken by">{esc(i["taken_by"])}</span>'
    return ""


def card_details(i: dict) -> str:
    """The rest of a task, shown when its card is clicked."""

    def para(label: str, key: str) -> str:
        return f"<p><b>{label}:</b> {esc(str(i[key]))}</p>" if i.get(key) else ""

    def items_of(label: str, key: str) -> str:
        if not i.get(key):
            return ""
        return (
            f"<p><b>{label}:</b></p><ul>" + "".join(f"<li>{esc(v)}</li>" for v in i[key]) + "</ul>"
        )

    time = []
    if "estimate" in i:
        time.append(f"estimate {hours(i['estimate'])}")
    if "owner_time" in i:
        time.append(f"the owner {hours(i['owner_time'])}")
    if "spent" in i:
        time.append(f"spent {hours(i['spent'])}")
    parts = [
        para("Purpose", "purpose"),
        para("Summary", "summary"),
        para("Description", "description"),
        items_of("Waits for the owner", "waits_for"),
        (
            f"<p><b>Requires:</b> {', '.join(esc(d) for d in i['depends_on'])}</p>"
            if i.get("depends_on")
            else ""
        ),
        f"<p><b>Time:</b> {', '.join(time)}</p>" if time else "",
        (
            f"<p><b>Touches:</b> {', '.join(esc(t) for t in i['touches'])}</p>"
            if i.get("touches")
            else ""
        ),
        (
            f"<p><b>Needs:</b> {', '.join(esc(t) for t in i['requires'])}</p>"
            if i.get("requires")
            else ""
        ),
        (f"<p><b>Suited for:</b> {SUITED_FOR[i['suited_for']]}</p>" if i.get("suited_for") else ""),
        para("Taken by", "taken_by"),
        para("Note", "note"),
        items_of("Log", "log"),
    ]
    body = "".join(parts)
    return f'<div class="more">{body}</div>' if body else ""


def search_text(i: dict) -> str:
    """Every field of a task as one lower-case line, for the board's search."""

    def flat(v: object) -> str:
        if isinstance(v, list):
            return " ".join(flat(x) for x in v)
        if isinstance(v, dict):
            return " ".join(flat(x) for x in v.values())
        return str(v)

    return f"{task_ref(i)} {flat(i)}".lower()


def card(i: dict, hidden: bool = False) -> str:
    meta = [f'<span class="tag">{esc(AREA_LABEL.get(i["area"], i["area"]))}</span>']
    if i.get("milestone"):
        meta.insert(0, '<span class="tag ms">★ Milestone</span>')
    if i["status"] == "needs-info":
        meta.insert(0, '<span class="tag asks">Waits for you</span>')
    if i["kind"] == "decision":
        meta.append('<span class="tag dec">Decision</span>')
    if i.get("release"):
        meta.append(
            f'<a class="tag reltag reltag-{esc(str(i["release"]))}" '
            f'href="#release-{esc(str(i["release"]))}">'
            f"Release {esc(str(i['release']))}</a>"
        )
    if i.get("suited_for") == "local":
        meta.append('<span class="tag">Local agent</span>')
    if i.get("done"):
        meta.append(f'<span class="tag">{esc(i["done"])}</span>')
    meta.append(taken_by(i))
    hover = i.get("purpose") or i.get("summary") or ""
    details = card_details(i) + dod_list(i)
    title = f'<div class="t">{esc(i["title"])}</div>'
    head = (
        f'<details class="cd"><summary title="{esc(hover)}">{title}'
        f'<div class="meta">{"".join(meta)}</div>'
        f'<div class="id"><b>{task_ref(i)}</b> · {esc(i["id"])}</div></summary>{details}</details>'
        if details
        else f'{title}<div class="meta">{"".join(meta)}</div>'
        f'<div class="id"><b>{task_ref(i)}</b> · {esc(i["id"])}</div>'
    )
    return (
        f'<div class="card" id="item-{esc(i["id"])}" data-status="{i["status"]}" '
        f'{"data-waits " if waits_on_owner(i) else ""}data-search="{esc(search_text(i))}"'
        f"{' hidden data-old' if hidden else ''}>{head}</div>"
    )


def task_ref(i: dict) -> str:
    return f"T-{i['nr']}"


def issue_ref(i: dict) -> str:
    return f"I-{i['nr']}"


def issue_row(i: dict, by_id: dict[str, dict]) -> str:
    details = "".join(
        f'<div class="iss-{k}"><b>{label}:</b> {esc(i[k])}</div>'
        for k, label in (
            ("cause", "Cause"),
            ("workaround", "Workaround"),
            ("fix", "Fix"),
            ("note", "Note"),
        )
        if i.get(k)
    )

    def link(ref: str) -> str:
        if ref in by_id:
            return f'<a href="#issue-{esc(ref)}">{issue_ref(by_id[ref])}</a>'
        return f'<a href="#item-{esc(ref)}">{esc(ref)}</a>'

    related = (
        '<div class="iss-rel">Related: ' + ", ".join(link(r) for r in i["related"]) + "</div>"
        if i.get("related")
        else ""
    )
    dates = esc(i["found"]) + (f" → {esc(i['resolved'])}" if i.get("resolved") else "")
    kind, area = ISSUE_KINDS[i["kind"]], AREA_LABEL.get(i["area"], i["area"])
    tags = f'<span class="tag">{kind}</span>' + (
        f' <span class="tag">{esc(area)}</span>' if area != kind else ""
    )
    text = " ".join(
        str(i.get(k, "")) for k in ("title", "cause", "workaround", "fix", "note", "id")
    )
    text = f"{issue_ref(i)} {text} {' '.join(i.get('related', []))}".lower()
    data = (
        f'data-status="{i["status"]}" data-severity="{i["severity"]}" '
        f'data-kind="{i["kind"]}" data-area="{esc(i["area"])}" '
        f'data-ref="{issue_ref(i).lower()}" data-text="{esc(text)}"'
    )
    return (
        f'<tr id="issue-{esc(i["id"])}" {data}>'
        f'<td class="ref"><a href="#issue-{esc(i["id"])}">{issue_ref(i)}</a></td>'
        f'<td><span class="sev sev-{i["severity"]}">{SEVERITY_LABEL[i["severity"]]}</span></td>'
        f'<td><div class="t">{esc(i["title"])}</div>{details}{related}'
        f'<div class="id">{esc(i["id"])}</div></td>'
        f'<td><span class="pill is-{i["status"]}">{ISSUE_STATUS_LABEL[i["status"]]}</span></td>'
        f"<td>{tags}</td>"
        f'<td class="n">{dates}</td></tr>'
    )


def select(name: str, label: str, options: list[tuple[str, str]], default: str = "") -> str:
    opts = "".join(
        f'<option value="{esc(v)}"{" selected" if v == default else ""}>{esc(t)}</option>'
        for v, t in options
    )
    return f'<label>{esc(label)} <select data-filter="{name}">{opts}</select></label>'


def section_issues(issues: list[dict]) -> str:
    def order(i: dict) -> tuple:
        resolved = i["status"] in RESOLVED
        return (
            resolved,
            SEVERITIES.index(i["severity"]),
            ISSUE_STATUSES.index(i["status"]),
            # Unresolved: oldest first within a severity; resolved: most recent first.
            i["resolved"] if resolved else i["found"],
        )

    rows = sorted(issues, key=order)
    by_id = {i["id"]: i for i in issues}
    unresolved = [i for i in issues if i["status"] not in RESOLVED]
    counts = Counter(i["severity"] for i in unresolved)
    summary = ", ".join(f"{counts[s]} {s}" for s in SEVERITIES if counts[s]) or "none"
    areas = sorted({i["area"] for i in issues}, key=list(AREA_LABEL).index)
    filters = (
        '<div class="iss-filters">'
        '<input type="search" data-filter="text" placeholder="Search, e.g. I-7 or charger"'
        ' aria-label="Search issues">'
        + select(
            "status",
            "Status",
            [("unresolved", "Unresolved"), ("", "All")]
            + [(s, ISSUE_STATUS_LABEL[s]) for s in ISSUE_STATUSES],
            "unresolved",
        )
        + select(
            "severity", "Severity", [("", "All")] + [(s, SEVERITY_LABEL[s]) for s in SEVERITIES]
        )
        + select("kind", "Kind", [("", "All")] + list(ISSUE_KINDS.items()))
        + select("area", "Area", [("", "All")] + [(a, AREA_LABEL.get(a, a)) for a in areas])
        + '<span class="n" id="iss-count"></span></div>'
    )
    head = (
        "<thead><tr><th>Ref</th><th>Severity</th><th>Issue</th><th>Status</th><th>Kind</th>"
        "<th>Found</th></tr></thead>"
    )
    table = (
        f'<table class="grid issues" id="iss-table">{head}<tbody>'
        + "".join(issue_row(i, by_id) for i in rows)
        + '</tbody></table><p class="empty" id="iss-none" hidden>No issues match.</p>'
    )
    return f"""
<section id="issues"><h2>Known issues</h2>
<p class="lead">Bugs, limitations and hardware faults, most severe first; refer to them as
<b>I-&lt;number&gt;</b>. {len(unresolved)} unresolved ({summary}) of {len(issues)}.
From <code>docs/issues.yaml</code>.</p>
{filters}{table}
</section>"""


def section_usecases(
    ucs: list[dict], runs: list[dict], items: list[dict], issues: list[dict]
) -> str:
    latest: dict[str, tuple[dict, dict]] = {}
    for run in runs:  # oldest first, so the newest result wins
        for r in run.get("results", []):
            latest[r["uc"]] = (run, r)
    titles = {i["id"]: i for i in items}
    issue_ids = {issue_ref(i): i["id"] for i in issues}

    def result_cell(u: dict) -> str:
        if u["status"] != "available":
            return '<span class="n">–</span>'
        if uc_ref(u) not in latest:
            return '<span class="res res-none">Not run</span>'
        run, r = latest[uc_ref(u)]
        links = "".join(
            f' <a href="#issue-{esc(issue_ids[i])}">{esc(i)}</a>' for i in r.get("issues", [])
        )
        note = f'<div class="n">{esc(r["note"])}</div>' if r.get("note") else ""
        return (
            f'<span class="res res-{r["result"]}">{RESULTS[r["result"]]}</span>'
            f'<div class="n">{esc(run["date"])}{links}</div>{note}'
        )

    def row(u: dict) -> str:
        guide = "".join(
            f'<div class="uc-more">{g.title}: <a href="#{overview_guide.slug(u[field], g)}">'
            f"{esc(u[field])}</a></div>"
            for field, g in (
                ("guide", overview_guide.USERS),
                ("dev_guide", overview_guide.DEVELOPERS),
            )
            if u.get(field)
        )
        pre = (
            '<div class="uc-more">Before: '
            + " ".join(esc(x) for x in u["preconditions"])
            + "</div>"
            if u.get("preconditions")
            else ""
        )
        exp = (
            f'<div class="uc-more">Works if: {esc(u["expected"])}</div>'
            if u.get("expected")
            else ""
        )
        rb = (
            '<div class="uc-more">Realized by: '
            + ", ".join(
                f'<a href="#item-{esc(t)}" title="{esc(titles[t]["title"])}">'
                f"{task_ref(titles[t])}</a> {pill(titles[t]['status'])}"
                for t in u["realized_by"]
            )
            + "</div>"
            if u.get("realized_by")
            else ""
        )
        note = f'<div class="uc-more">{esc(u["note"])}</div>' if u.get("note") else ""
        last = latest.get(uc_ref(u), (None, {}))[1].get("result", "none")
        text = f"{uc_ref(u)} {u['title']} {u.get('expected', '')} {u.get('note', '')} {u['id']}"
        data = (
            f'data-role="{u["role"]}" data-status="{u["status"]}" data-kind="{u["kind"]}" '
            f'data-result="{last if u["status"] == "available" else ""}" '
            f'data-ref="{uc_ref(u).lower()}" data-text="{esc(text.lower())}"'
        )
        return (
            f'<tr id="uc-{esc(u["id"])}" {data}>'
            f'<td class="ref"><a href="#uc-{esc(u["id"])}">{uc_ref(u)}</a></td>'
            f'<td><div class="t">{esc(u["title"])}</div>{pre}{exp}{guide}{rb}{note}</td>'
            f"<td>{UC_ROLES[u['role']]}</td>"
            f'<td><span class="pill uc-{u["status"]}">{UC_STATUSES[u["status"]]}</span></td>'
            f'<td><span class="tag">{UC_KINDS[u["kind"]]}</span></td>'
            f"<td>{result_cell(u)}</td></tr>"
        )

    order = list(UC_ROLES)
    rows = sorted(
        ucs, key=lambda u: (order.index(u["role"]), list(UC_STATUSES).index(u["status"]), u["nr"])
    )
    avail = [u for u in ucs if u["status"] == "available"]
    res = Counter(latest[uc_ref(u)][1]["result"] if uc_ref(u) in latest else "none" for u in avail)
    tally = ", ".join(f"{res[k]} {v.lower()}" for k, v in RESULTS.items() if res[k])
    tally = f"{tally + ', ' if tally else ''}{res['none']} not run"
    last_run = f"Latest test run: {esc(runs[-1]['date'])}." if runs else "No test run yet."
    filters = (
        '<div class="iss-filters">'
        '<input type="search" data-filter="text" placeholder="Search, e.g. UC-23 or backup"'
        ' aria-label="Search use cases">'
        + select("role", "Role", [("", "All")] + list(UC_ROLES.items()))
        + select("status", "Status", [("", "All")] + list(UC_STATUSES.items()))
        + select("kind", "Kind", [("", "All")] + list(UC_KINDS.items()))
        + select(
            "result",
            "Last result",
            [("", "All")] + list(RESULTS.items()) + [("none", "Not run")],
        )
        + '<span class="n" id="uc-count"></span></div>'
    )
    head = (
        "<thead><tr><th>Ref</th><th>Use case</th><th>Role</th><th>Status</th><th>Kind</th>"
        "<th>Last result</th></tr></thead>"
    )
    table = (
        f'<table class="grid issues usecases" id="uc-table">{head}<tbody>'
        + "".join(row(u) for u in rows)
        + '</tbody></table><p class="empty" id="uc-none" hidden>No use cases match.</p>'
    )
    return f"""
<section id="usecases"><h2>Use cases</h2>
<p class="lead">What the system lets each role do; refer to them as <b>UC-&lt;number&gt;</b>.
The {len(avail)} available ones are the function tests: each test run follows the users
guide and records the result. Planned and idea use cases show what the roadmap is for.
{tally}. {last_run} From <code>docs/usecases.yaml</code> and <code>docs/testruns/</code>.</p>
{filters}{table}
</section>"""


def section_graph(items: list[dict], current: set[int]) -> str:
    """Dependencies, drawn in the browser (GRAPH_JS) for the chosen scope, at readable size."""
    linked = {d for i in items for d in i.get("depends_on", [])}
    linked |= {i["id"] for i in items if i.get("depends_on")}
    nodes = [
        {
            "id": mermaid_id(i["id"]),
            "label": i["title"].replace('"', "'"),
            "ref": f"T-{i['nr']}" if i.get("nr") else "",
            "status": i["status"],
            "current": i.get("release") in current,
            "deps": [mermaid_id(d) for d in i.get("depends_on", [])],
        }
        for i in items
        if i["id"] in linked
    ]
    # The owner's open questions are nodes of their own, so the graph shows what blocks.
    for i in items:
        if i["status"] != "needs-info":
            continue
        node = next((n for n in nodes if n["id"] == mermaid_id(i["id"])), None)
        if node is None:
            node = {
                "id": mermaid_id(i["id"]),
                "label": i["title"].replace('"', "'"),
                "ref": f"T-{i['nr']}",
                "status": i["status"],
                "current": i.get("release") in current,
                "deps": [],
            }
            nodes.append(node)
        for n, question in enumerate(i["waits_for"], 1):
            qid = f"{node['id']}__q{n}"
            nodes.append(
                {
                    "id": qid,
                    "label": "Owner: " + question.replace('"', "'"),
                    "ref": "",
                    "status": "question",
                    "current": node["current"],
                    "deps": [],
                }
            )
            node["deps"].append(qid)
    scopes = [
        ("current", "This release"),
        ("open", "Open work"),
        ("all", f"Everything ({len(nodes)})"),
    ]
    buttons = "".join(
        f'<button type="button" data-scope="{k}"{' aria-pressed="true"' if k == "current" else ""}>'
        f"{v}</button>"
        for k, v in scopes
    )
    return f"""
<section id="dependencies"><h2>Dependencies</h2>
<p class="lead">Items that depend on each other. Arrows point from a prerequisite to what
needs it. <i>This release</i> shows its tasks and what they need; <i>Open work</i> everything
not done and its prerequisites. Large graphs keep a readable size: scroll, or zoom.</p>
<div class="graph-bar"><div class="seg-btns">{buttons}</div>
<div class="zoom-btns"><button type="button" data-zoom="-1" aria-label="Zoom out">−</button>
<button type="button" data-zoom="0">Fit</button>
<button type="button" data-zoom="1" aria-label="Zoom in">+</button></div></div>
{legend(LEGEND, "s", STATUS_LABEL)}
<div class="graph-wrap" id="graph-wrap"><div id="graph"></div></div>
<script type="application/json" id="graph-data">{json.dumps(nodes)}</script>
</section>"""


def section_decisions(items: list[dict], adrs: list[dict]) -> str:
    rows = []
    for i in (i for i in items if i["kind"] == "decision"):
        chosen = i.get("chosen", "")
        opts = "".join(
            f'<li class="{"chosen" if chosen and o.startswith(chosen.split(",")[0]) else ""}">'
            f"{esc(o)}</li>"
            for o in i.get("options", [])
        )
        result = f'<div class="chosen-txt">Chosen: {esc(chosen)}</div>' if chosen else ""
        adr = f"ADR {esc(i['adr'])}" if i.get("adr") else "—"
        rows.append(
            f'<tr><td><div class="t">{esc(i["title"])}</div>{result}</td>'
            f'<td>{pill(i["status"])}</td><td><ul class="opts">{opts}</ul></td>'
            f"<td>{adr}</td></tr>"
        )
    timeline = "".join(
        f'<li><span class="d">{esc(a["date"])}</span><b>{esc(a["number"])}</b> '
        f"{esc(a['title'].split('—', 1)[-1].strip())} "
        f'<span class="tag">{esc(a["status"])}{" · amended" if a["amended"] else ""}</span></li>'
        for a in adrs
    )
    return f"""
<section id="decisions"><h2>Decisions and options</h2>
<table class="grid"><thead><tr><th>Question</th><th>Status</th><th>Options</th><th>ADR</th>
</tr></thead><tbody>{"".join(rows)}</tbody></table>
<h3>Decisions taken (ADRs)</h3><ol class="timeline">{timeline}</ol>
</section>"""


def section_coverage(rows: list[dict], items: list[dict]) -> str:
    path_to_item = {p: i for i in items for p in i.get("paths", [])}
    sections: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        sections[r["section"]].append(r)
    labels = {b: b for b in CATALOGUE_BUCKETS}
    labels["Missing"] = "Missing / new"
    summary = "".join(
        f'<tr><th>{esc(name)}</th><td class="barcell">'
        f"{stacked_bar(Counter(r['bucket'] for r in rs), CATALOGUE_BUCKETS, 'c', labels)}</td>"
        f'<td class="n">{sum(r["bucket"] == "Available" for r in rs)}/{len(rs)}</td></tr>'
        for name, rs in sections.items()
    )
    if not rows:
        return ""
    detail = []
    for name, rs in sections.items():
        body = []
        for r in rs:
            linked = [path_to_item[p] for p in r["paths"] if p in path_to_item]
            link = (
                f'<a href="#item-{esc(linked[0]["id"])}">{esc(linked[0]["id"])}</a>'
                if linked
                else ""
            )
            paths = "<br>".join(f"<code>{esc(p)}</code>" for p in r["paths"]) or esc(r["path_text"])
            body.append(
                f"<tr><td>{esc(r['data'])}</td><td>{paths}</td><td>{esc(r['source'])}</td>"
                f'<td><span class="pill c-{r["bucket"]}">{esc(r["status"])}</span></td>'
                f"<td>{link}</td></tr>"
            )
        detail.append(
            f'<details><summary>{esc(name)} <span class="n">{len(rs)}</span></summary>'
            '<table class="grid"><thead><tr><th>Data</th>'
            f"<th>{esc(CFG.catalogue_name)}</th><th>Source</th>"
            f"<th>Status</th><th>Roadmap</th></tr></thead><tbody>{''.join(body)}"
            "</tbody></table></details>"
        )
    return f"""
<section id="data"><h2>Data coverage</h2>
<p class="lead">From the data catalogue: which {esc(CFG.catalogue_label)} are
{esc(CFG.catalogue_available)}, planned or missing.</p>
{legend(CATALOGUE_BUCKETS, "c", labels)}
<table class="areas">{summary}</table>
{"".join(detail)}
</section>"""


def section_architecture(diagrams: list[tuple[str, str]], images, members) -> str:
    if not (diagrams or images or members):
        return ""
    diag = "".join(f'<h3>{esc(h)}</h3><pre class="mermaid">{esc(d)}</pre>' for h, d in diagrams)
    img_rows = "".join(
        f"<tr><td>{esc(n)}</td><td><code>{esc(i)}</code></td></tr>" for n, i in images
    )
    mem_rows = "".join(
        f"<tr><td>{esc(k)}</td><td><b>{esc(n)}</b></td>"
        f"<td>{', '.join(f'<code>{esc(d)}</code>' for d in deps)}</td></tr>"
        for k, n, deps in members
    )
    return f"""
<section id="architecture"><h2>Architecture and technology</h2>
{diag}
<div class="two">
{f'<div><h3>Containers</h3><table class="grid">{img_rows}</table></div>' if images else ""}
{f'<div><h3>Python packages</h3><table class="grid">{mem_rows}</table></div>' if members else ""}
</div>
</section>"""


# ── Page ─────────────────────────────────────────────────────────────────────

CSS = asset("overview.css")

JS = asset("graph.js")

# Search and filters for the issues table. Plain script; without it every issue is shown.
ISSUES_JS = asset("issues.js")


# The "Contents" menu of each view: fold out, close on a choice, outside click or Escape;
# the bar shows the section in view.
TOC_JS = asset("toc.js")

USECASES_JS = asset("usecases.js")

# Search and the "waits for the owner" filter on the board. Plain script; without it every
# card is shown.
BOARD_JS = asset("board.js")


# The views: "About <project>" (#about or no hash), the users guide (#guide or a #g-... heading),
# the developers guide if there is one (#devguide or #dg-...) and the project status (any
# other hash, which is also the anchor to scroll to).
# Plain script, so the tabs work even without the CDN.
VIEW_JS = asset("view.js")

# Marks entries finished since this browser last opened the page. Only a convenience: the
# date is kept in localStorage, per viewer and device, and the page works without it.
CHANGELOG_JS = asset("changelog.js")

TABS_CSS = asset("tabs.css")


def project_toc(has: dict[str, bool]) -> str:
    entries = (
        ("overview", "Overview"),
        ("releases", "Releases"),
        ("changes", "Changes"),
        ("board", "Board"),
        ("issues", "Issues"),
        ("usecases", "Use cases"),
        ("dependencies", "Dependencies"),
        ("decisions", "Decisions"),
        ("data", "Data"),
        ("architecture", "Architecture"),
    )
    return "".join(f'<a href="#{h}">{t}</a>' for h, t in entries if has.get(h, True))


def configure(root: Path) -> None:
    """Read overview.toml and set the module's project settings."""
    global ROOT, CFG, AREA_LABEL, UC_ROLES
    ROOT = root.resolve()
    CFG = config.load(ROOT)
    AREA_LABEL = dict(CFG.areas)
    UC_ROLES = dict(CFG.roles)
    overview_guide.REPO_URL = CFG.blob_url


def build(root: Path, out: Path) -> None:
    configure(root)
    items, rows, adrs = read_roadmap(), read_catalogue(), read_adrs()
    issues = read_issues({i["id"] for i in items})
    ucs = read_usecases({i["id"] for i in items})
    runs = read_testruns(ucs, {issue_ref(i) for i in issues})
    releases, gates = read_releases(items)
    images, members = read_stack()
    diagrams = read_mermaid()
    pitch = overview_pitch.read_pitch(ROOT, {i["id"] for i in items}, CFG.language)
    body = "".join(
        [
            section_summary(items, rows, issues),
            section_releases(releases, gates, items, issues),
            section_changelog(items),
            section_board(items),
            section_issues(issues),
            section_usecases(ucs, runs, items, issues) if ucs else "",
            section_graph(items, {r["nr"] for r in releases if r["status"] == "doing"}),
            section_decisions(items, adrs),
            section_coverage(rows, items),
            section_architecture(diagrams, images, members),
        ]
    )
    toc = project_toc(
        {
            "usecases": bool(ucs),
            "data": bool(rows),
            "architecture": bool(diagrams or images or members),
        }
    )
    name = esc(CFG.name)
    changelog_js = CHANGELOG_JS.replace("project-overview-seen", f"{CFG.slug}-overview-seen")
    guides = overview_guide.guides(ROOT)

    def tab(title: str) -> str:
        return overview_pitch.inline(overview_pitch.word(title, pitch))

    about: overview_pitch.Text = f"About {CFG.name}"
    if pitch["bilingual"]:
        about = {"sv": f"Om {CFG.name}", "en": about}
    about_tab = overview_pitch.inline(about)
    guide_tabs = "".join(
        f'\n<a href="#{g.view}" data-view="{g.view}">{tab(g.title)}</a>' for g in guides
    )
    only = overview_pitch.only_note(
        pitch,
        CFG.language,
        "Den här delen finns bara på engelska.",
        "This part is only in Swedish.",
    )
    guide_views = "\n".join(
        f'<div id="view-{g.view}" class="view" hidden>{only}'
        f"{overview_guide.section_guide(ROOT, g)}</div>"
        for g in guides
    )
    page = f"""<!DOCTYPE html>
<html lang="{CFG.language}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{name} – project overview</title>{overview_pitch.FONTS}
<style>{CSS}{TABS_CSS}{overview_pitch.CSS}{overview_guide.CSS}</style></head><body>
<nav class="tabs" aria-label="View"><a href="#about" data-view="pitch">{about_tab}</a>
<a href="#overview" data-view="project">{tab("Project status")}</a>{guide_tabs}</nav>
<div id="view-pitch" class="view">
{overview_pitch.section_pitch(pitch, items, rows, done_items(items), short_date, CFG)}</div>
<div id="view-project" class="view" hidden>{only}
<header><h1>{name} – project overview</h1>
<div class="rev">Generated {date.today().isoformat()} from commit {esc(git_revision())} ·
project-overview</div></header>
{overview_guide.toc_nav(toc)}
<main>{body}</main></div>
{guide_views}
<script>{VIEW_JS}{changelog_js}{ISSUES_JS}{USECASES_JS}{TOC_JS}{BOARD_JS}</script>
<script type="module">{JS}</script></body></html>"""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    for file in overview_pitch.media_files(ROOT, pitch):
        shutil.copyfile(file, out.parent / file.name)
    print(
        f"wrote {out} ({len(items)} roadmap items, {len(issues)} issues, {len(ucs)} use cases, "
        f"{len(rows)} catalogue rows, {len(adrs)} ADRs)"
    )


def main(argv: list[str] | None = None) -> None:  # also: project-overview build
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path("."), help="the project root")
    parser.add_argument("--out", type=Path, help="default: <root>/build/overview.html")
    args = parser.parse_args(argv)
    build(args.root, args.out or args.root / "build/overview.html")
