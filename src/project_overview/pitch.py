"""The "About <project>" tab of the project overview: a plain-language pitch.

Copy comes from docs/pitch.yaml. Nothing about status is written there: each capability
lists roadmap ids, and its progress is computed from docs/roadmap.yaml, so the pitch can
never claim more than the roadmap does. Used by project_overview.build.
"""

from __future__ import annotations

import html
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import yaml

from project_overview.assets import asset

esc = html.escape


def read_pitch(root: Path, item_ids: set[str]) -> dict:
    pitch = yaml.safe_load((root / "docs/pitch.yaml").read_text()) or {}
    pitch["root"] = root
    for key in ("problems", "steps", "capabilities", "built_on"):
        pitch[key] = pitch.get(key) or []
    for cap in pitch["capabilities"]:
        for item_id in cap["items"]:
            if item_id not in item_ids:
                raise SystemExit(
                    f"pitch: {cap['title']!r} refers to unknown roadmap id {item_id!r}"
                )
    return pitch


def capability_state(cap: dict, by_id: dict[str, dict]) -> tuple[str, str, list[str]]:
    """(css class, label, per-step statuses ordered done-first) for one capability."""
    order = {
        "done": 0,
        "review": 1,
        "doing": 2,
        "planned": 3,
        "needs-info": 4,
        "idea": 5,
        "dropped": 6,
    }
    steps = sorted((by_id[i]["status"] for i in cap["items"]), key=order.__getitem__)
    done = steps.count("done")
    if done == len(steps):
        return "live", "Works today", steps
    if done or "doing" in steps or "review" in steps:
        return "partial", f"{done} of {len(steps)} steps done", steps
    if "planned" in steps or "needs-info" in steps:
        return "planned", "Planned", steps
    return "idea", "Idea", steps


# ── Hero picture ─────────────────────────────────────────────────────────────


VIDEO_TYPES = {".mp4": "video/mp4", ".webm": "video/webm"}


def hero_files(root: Path, pitch: dict) -> list[Path]:
    """Files the page loads by relative path; the build copies them next to the page."""
    path = pitch.get("hero_video")
    if not path:
        return []
    file = root / path
    if file.suffix.lower() not in VIDEO_TYPES:
        raise SystemExit(f"pitch: hero_video {path} must be an .mp4 or .webm file")
    if not file.is_file():
        raise SystemExit(f"pitch: hero_video {path} does not exist")
    return [file]


IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp"}


def screenshot_files(root: Path, pitch: dict) -> list[Path]:
    """The screenshots (pitch.yaml: screenshots, [{path, caption}]), checked."""
    files = []
    for shot in pitch.get("screenshots", []):
        path = shot.get("path") if isinstance(shot, dict) else None
        if not path:
            raise SystemExit("pitch: each screenshot needs a path")
        file = root / path
        if file.suffix.lower() not in IMAGE_TYPES:
            raise SystemExit(f"pitch: screenshot {path} must be a .png, .jpg or .webp file")
        if not file.is_file():
            raise SystemExit(f"pitch: screenshot {path} does not exist")
        files.append(file)
    names = [f.name for f in files + hero_files(root, pitch)]
    if len(names) != len(set(names)):
        raise SystemExit("pitch: the video and screenshots need different file names")
    return files


def media_files(root: Path, pitch: dict) -> list[Path]:
    """Every file the page loads by relative path; the build copies them next to the page."""
    return hero_files(root, pitch) + screenshot_files(root, pitch)


def screenshots(root: Path, pitch: dict) -> str:
    """A row of screenshots, each with its caption, or nothing."""
    files = screenshot_files(root, pitch)
    if not files:
        return ""
    figures = "".join(
        f'<figure><img src="{esc(f.name)}" alt="{esc(s.get("caption", ""))}" loading="lazy">'
        f"<figcaption>{esc(s.get('caption', ''))}</figcaption></figure>"
        for f, s in zip(files, pitch["screenshots"], strict=True)
    )
    heading = esc(pitch.get("screenshots_heading", "In the app"))
    return (
        f'\n<section class="shots">\n  <h2>{heading}</h2>\n'
        f'  <div class="shot-row">{figures}</div>\n</section>'
    )


def hero_picture(root: Path, pitch: dict) -> str:
    """The project's own video or illustration (pitch.yaml: hero_video or hero_svg), or nothing.

    A video is shown muted and looping, with controls, from a file next to the page.
    """
    video = pitch.get("hero_video")
    if video:
        file = hero_files(root, pitch)[0]
        label = esc(pitch.get("hero_video_label", f"Demo of {pitch.get('headline', '')}".strip()))
        return (
            f'<div class="hero-media"><video class="hero-video" autoplay muted loop playsinline '
            f'controls preload="metadata" aria-label="{label}">'
            f'<source src="{esc(file.name)}" type="{VIDEO_TYPES[file.suffix.lower()]}">'
            "</video></div>"
        )
    path = pitch.get("hero_svg")
    if not path:
        return ""
    svg = (root / path).read_text()
    if "<script" in svg.lower():
        raise SystemExit(f"pitch: {path} contains a script; use a plain SVG")
    return f'<div class="chart">{svg}</div>'


# ── Section ──────────────────────────────────────────────────────────────────


def section_pitch(
    pitch: dict,
    items: list[dict],
    rows: list[dict],
    recent: list[dict],
    short_date: Callable[[str], str],
    cfg,
) -> str:
    """recent: completed roadmap items, newest first; short_date formats an ISO date."""
    by_id = {i["id"]: i for i in items}
    news = "".join(
        f'<li data-done="{esc(i["done"])}"{' class="ms"' if i.get("milestone") else ""}>'
        f'<span class="news-date">{short_date(i["done"])}</span>'
        f"<span>{'<b class="news-ms">Milestone</b> ' if i.get('milestone') else ''}"
        f'{esc(i.get("summary", i["title"]))}<span class="news-new">New</span></span></li>'
        for i in recent[: pitch.get("recent_count", 5)]
    )

    problems = "".join(
        f'<div class="problem"><h3>{esc(p["title"])}</h3><p>{esc(p["text"])}</p></div>'
        for p in pitch["problems"]
    )
    steps = "".join(
        f'<li><span class="step-n">{n}</span><h3>{esc(s["title"])}</h3><p>{esc(s["text"])}</p></li>'
        for n, s in enumerate(pitch["steps"], 1)
    )

    caps = []
    for cap in pitch["capabilities"]:
        css, label, states = capability_state(cap, by_id)
        meter = "".join(f'<span class="m m-{s}"></span>' for s in states)
        caps.append(
            f'<li class="cap cap-{css}"><div><h3>{esc(cap["title"])}</h3>'
            f"<p>{esc(cap['text'])}</p></div>"
            f'<div class="cap-state"><span class="meter" aria-hidden="true">{meter}</span>'
            f'<span class="cap-label">{esc(label)}</span></div></li>'
        )

    sections: dict[str, Counter] = {}
    for r in rows:
        sections.setdefault(r["section"], Counter())[r["bucket"]] += 1
    dot_rows = "".join(
        f'<div class="dots-row"><span class="dots-name">{esc(name)}</span><span class="dots">'
        + "".join(
            f'<span class="dot dot-{b}" title="{esc(b)}"></span>'
            for b in ("Available", "Derived", "Planned", "Missing")
            for _ in range(c[b])
        )
        + "</span></div>"
        for name, c in sections.items()
    )
    total = len(rows)
    onboard = sum(r["bucket"] == "Available" for r in rows)
    avail, label = esc(cfg.catalogue_available), esc(cfg.catalogue_label)
    measures = (
        f"""
<section class="measures">
  <h2>{total} {label} mapped, {onboard} already {avail}</h2>
  <p class="sub">Each dot is one {esc(cfg.catalogue_row)} in the project's data catalogue.</p>
  <div class="dot-key"><span><i class="dot dot-Available"></i>{avail.capitalize()}</span>
  <span><i class="dot dot-Derived"></i>Derived</span>
  <span><i class="dot dot-Planned"></i>Planned</span>
  <span><i class="dot dot-Missing"></i>Wanted</span></div>
  {dot_rows}
</section>"""
        if rows
        else ""
    )
    name = esc(cfg.name)

    def block(cls: str, heading: str, inner: str) -> str:
        return f'<section class="{cls}">\n  <h2>{esc(heading)}</h2>\n{inner}\n</section>'

    built = "".join(
        f"<li><b>{esc(b['name'])}</b><span>{esc(b['text'])}</span></li>" for b in pitch["built_on"]
    )

    parts = [
        f"""
<section class="hero">
  <div class="hero-text">
    <p class="boat">{name}</p>
    <h1>{esc(pitch.get("headline", cfg.name))}</h1>
    <p class="lead">{esc(pitch.get("lead", ""))}</p>
  </div>
  {hero_picture(pitch["root"], pitch)}
</section>""",
        screenshots(pitch["root"], pitch),
    ]
    if problems:
        heading = pitch.get("problems_heading", "The problem")
        parts.append(block("problems", heading, f'  <div class="problem-grid">{problems}</div>'))
    if steps:
        parts.append(block("how", "How it works", f'  <ol class="steps">{steps}</ol>'))
    if caps:
        heading = pitch.get("capabilities_heading", f"What {cfg.name} can do")
        parts.append(
            block(
                "caps",
                heading,
                '  <p class="sub">The bars show how many of the steps behind each capability'
                f' are done.</p>\n  <ul class="cap-list">{"".join(caps)}</ul>',
            )
        )
    if news:
        parts.append(
            block(
                "news",
                "Latest news",
                f'  <ol class="news-list">{news}</ol>\n'
                '  <p class="more"><a href="#changes">All changes</a></p>',
            )
        )
    parts.append(measures)
    if built:
        heading = pitch.get("built_on_heading", "Built on")
        parts.append(block("built", heading, f'  <ul class="built-list">{built}</ul>'))
    note = esc(pitch.get("note", ""))
    return f"""
<div class="pitch">{"".join(parts)}
<p class="honest">{note}
<a href="#overview">See the project status in detail</a>.</p>
</div>"""


CSS = asset("pitch.css")

FONTS = (
    '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
    "family=Archivo:wdth,wght@100..125,400..700&"
    'family=Source+Serif+4:ital,wght@1,400&display=swap">'
)
