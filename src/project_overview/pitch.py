"""The "About <project>" tab of the project overview: a plain-language pitch.

Copy comes from docs/pitch.yaml. Nothing about status is written there: each capability
lists roadmap ids, and its progress is computed from docs/roadmap.yaml, so the pitch can
never claim more than the roadmap does. Used by project_overview.build.

The tab can be in Swedish and English: the second language is in docs/pitch.sv.yaml (or
pitch.en.yaml, in a project whose own language is Swedish). Both are then in the page, next to
each other. On its own the page shows the project's language; a page around it that sets
data-lang on <html> chooses.
"""

from __future__ import annotations

import html
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path

import yaml

from project_overview.assets import asset

esc = html.escape


# The page's own words: (English, Swedish).
BARS = "The bars show how many of the steps behind each capability are done."
WORDS = {
    "In the app": "I appen",
    "The problem": "Problemet",
    "How it works": "Så fungerar det",
    "Built on": "Byggt på",
    "Works today": "Fungerar i dag",
    "Planned": "Planerat",
    "Idea": "Idé",
    "Latest news": "Senaste nytt",
    "Milestone": "Milstolpe",
    "New": "Nytt",
    "All changes": "Alla ändringar",
    "All finished tasks": "Alla färdiga uppgifter",
    "Derived": "Beräknas",
    "Wanted": "Önskas",
    "See the project status in detail": "Se projektets läge i detalj",
    BARS: "Staplarna visar hur många av stegen bakom varje del som är klara.",
    "Project status": "Projektets läge",
    "Users guide": "Användarguide",
    "Developers guide": "Utvecklarguide",
}
LANGUAGES = ("sv", "en")
TEXTS = (
    "headline",
    "lead",
    "note",
    "screenshots_heading",
    "problems_heading",
    "capabilities_heading",
    "news_heading",
    "built_on_heading",
)
LISTS = {
    "screenshots": ("caption",),
    "problems": ("title", "text"),
    "steps": ("title", "text"),
    "capabilities": ("title", "text"),
    "news": ("text",),
    "built_on": ("name", "text"),
}


def read_pitch(root: Path, item_ids: set[str], language: str = "en") -> dict:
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
    for entry in pitch.get("news") or []:
        try:
            entry["date"] = date.fromisoformat(str(entry["date"])).isoformat()
        except (KeyError, ValueError):
            raise SystemExit("pitch: each entry in news needs a date, YYYY-MM-DD") from None
        if not entry.get("text"):
            raise SystemExit(f"pitch: the news of {entry['date']} has no text")
    add_translation(root, pitch, language)
    return pitch


def add_translation(root: Path, pitch: dict, language: str) -> None:
    """Make every text {"sv": ..., "en": ...}, if the pitch has a second language."""
    other = next(x for x in LANGUAGES if x != language)
    path = root / f"docs/pitch.{other}.yaml"
    pitch["bilingual"] = path.is_file()
    if not path.is_file():
        return
    translation = yaml.safe_load(path.read_text()) or {}
    pitch["catalogue_words"] = translation.get("catalogue") or {}

    def join(own: dict, theirs: dict, keys: tuple[str, ...], where: str) -> None:
        for key in keys:
            if bool(own.get(key)) != bool(theirs.get(key)) and key != "name":
                raise SystemExit(f"{path.name}: {where}{key} must be in both languages or none")
            if own.get(key):
                own[key] = {language: own[key], other: theirs.get(key) or own[key]}

    join(pitch, translation, TEXTS, "")
    for key, fields in LISTS.items():
        own, theirs = pitch.get(key) or [], translation.get(key) or []
        if len(own) != len(theirs):
            raise SystemExit(f"{path.name}: {key} has {len(theirs)} entries, not {len(own)}")
        for n, (mine, yours) in enumerate(zip(own, theirs, strict=True), 1):
            join(mine, yours, fields, f"{key} {n}: ")


Text = str | dict[str, str]


def both(tag: str, text: Text, attributes: str = "") -> str:
    """The text in an element, or in two next to each other when it is in two languages."""
    if isinstance(text, str):
        return f"<{tag}{attributes}>{esc(text)}</{tag}>"
    return "".join(
        f'<{tag} lang="{x}"{attributes}>{esc(text[x])}</{tag}>' for x in LANGUAGES if x in text
    )


def word(text: str, pitch: dict) -> Text:
    """One of the page's own words, in Swedish too when the pitch is."""
    return {"sv": WORDS[text], "en": text} if pitch.get("bilingual") else text


def inline(text: Text) -> str:
    return esc(text) if isinstance(text, str) else both("span", text)


def only_note(pitch: dict, language: str, sv: str, en: str) -> str:
    """Tells the reader of the other language that this part is only in the project's own."""
    if not pitch.get("bilingual"):
        return ""
    other, text = ("sv", sv) if language == "en" else ("en", en)
    return f'<p lang="{other}" class="only">{esc(text)}</p>'


def capability_state(cap: dict, by_id: dict[str, dict], pitch: dict) -> tuple[str, Text, list[str]]:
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
        return "live", word("Works today", pitch), steps
    if done or "doing" in steps or "review" in steps:
        label: Text = f"{done} of {len(steps)} steps done"
        if pitch.get("bilingual"):
            label = {"sv": f"{done} av {len(steps)} steg klara", "en": label}
        return "partial", label, steps
    if "planned" in steps or "needs-info" in steps:
        return "planned", word("Planned", pitch), steps
    return "idea", word("Idea", pitch), steps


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


def screenshots(root: Path, pitch: dict, language: str = "en") -> str:
    """A row of screenshots, each with its caption, or nothing."""
    files = screenshot_files(root, pitch)
    if not files:
        return ""

    def figure(name: str, caption: Text) -> str:
        alt = f'alt="{esc(caption if isinstance(caption, str) else caption[language])}"'
        if isinstance(caption, dict):
            alt += "".join(f' data-alt-{x}="{esc(caption[x])}"' for x in LANGUAGES)
        return (
            f'<figure><img src="{esc(name)}" {alt} loading="lazy">'
            f"<figcaption>{inline(caption)}</figcaption></figure>"
        )

    figures = "".join(
        figure(f.name, s.get("caption", ""))
        for f, s in zip(files, pitch["screenshots"], strict=True)
    )
    heading = both("h2", pitch.get("screenshots_heading") or word("In the app", pitch))
    return (
        f'\n<section class="shots">\n  {heading}\n'
        f'  <div class="shot-row">{figures}</div>\n</section>'
    )


def hero_picture(root: Path, pitch: dict) -> str:
    """The project's own video or illustration (pitch.yaml: hero_video or hero_svg), or nothing.

    A video is shown muted and looping, with controls, from a file next to the page.
    """
    video = pitch.get("hero_video")
    if video:
        file = hero_files(root, pitch)[0]
        label = esc(pitch.get("hero_video_label", "Demo"))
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
    milestone, new = inline(word("Milestone", pitch)), inline(word("New", pitch))
    news = "".join(
        f'<li data-done="{esc(i["done"])}"{' class="ms"' if i.get("milestone") else ""}>'
        f'<span class="news-date">{short_date(i["done"])}</span>'
        f"<span>{'<b class="news-ms">' + milestone + '</b> ' if i.get('milestone') else ''}"
        f'{esc(i.get("summary", i["title"]))}<span class="news-new">{new}</span></span></li>'
        for i in recent[: pitch.get("recent_count", 5)]
    )
    own_news = pitch.get("news") or []
    if own_news:  # the project's own list instead of the finished items, newest first
        news = "".join(
            f'<li data-done="{n["date"]}"><span class="news-date">{short_date(n["date"])}</span>'
            f'<span>{inline(n["text"])}<span class="news-new">{new}</span></span></li>'
            for n in sorted(own_news, key=lambda n: n["date"], reverse=True)
        )

    problems = "".join(
        f'<div class="problem">{both("h3", p["title"])}{both("p", p["text"])}</div>'
        for p in pitch["problems"]
    )
    steps = "".join(
        f'<li><span class="step-n">{n}</span>{both("h3", s["title"])}{both("p", s["text"])}</li>'
        for n, s in enumerate(pitch["steps"], 1)
    )

    caps = []
    for cap in pitch["capabilities"]:
        css, label, states = capability_state(cap, by_id, pitch)
        meter = "".join(f'<span class="m m-{s}"></span>' for s in states)
        caps.append(
            f'<li class="cap cap-{css}"><div>{both("h3", cap["title"])}'
            f"{both('p', cap['text'])}</div>"
            f'<div class="cap-state"><span class="meter" aria-hidden="true">{meter}</span>'
            f'<span class="cap-label">{inline(label)}</span></div></li>'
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
    avail: Text = cfg.catalogue_available
    heading: Text = f"{total} {cfg.catalogue_label} mapped, {onboard} already {avail}"
    dots: Text = f"Each dot is one {cfg.catalogue_row} in the project's data catalogue."
    key: Text = avail.capitalize()
    if pitch.get("bilingual"):  # the Swedish words are in pitch.sv.yaml, under catalogue
        words = pitch["catalogue_words"]
        if rows and not all(words.get(k) for k in ("heading", "sub", "available")):
            raise SystemExit("pitch.sv.yaml: catalogue needs heading, sub and available")
        counts = {"total": total, "available": onboard}
        heading = {"sv": words.get("heading", "").format(**counts), "en": heading}
        dots = {"sv": words.get("sub", ""), "en": dots}
        key = {"sv": words.get("available", ""), "en": key}
    measures = (
        f"""
<section class="measures">
  {both("h2", heading)}
  {both("p", dots, ' class="sub"')}
  <div class="dot-key"><span><i class="dot dot-Available"></i>{inline(key)}</span>
  <span><i class="dot dot-Derived"></i>{inline(word("Derived", pitch))}</span>
  <span><i class="dot dot-Planned"></i>{inline(word("Planned", pitch))}</span>
  <span><i class="dot dot-Missing"></i>{inline(word("Wanted", pitch))}</span></div>
  {dot_rows}
</section>"""
        if rows
        else ""
    )
    name = esc(cfg.name)

    def block(cls: str, heading: Text, inner: str) -> str:
        return f'<section class="{cls}">\n  {both("h2", heading)}\n{inner}\n</section>'

    built = "".join(
        f"<li>{both('b', b['name'])}{both('span', b['text'])}</li>" for b in pitch["built_on"]
    )

    sub = ' class="sub"'
    parts = [
        f"""
<section class="hero">
  <div class="hero-text">
    <p class="boat">{name}</p>
    {both("h1", pitch.get("headline", cfg.name))}
    {both("p", pitch.get("lead", ""), ' class="lead"')}
  </div>
  {hero_picture(pitch["root"], pitch)}
</section>""",
        screenshots(pitch["root"], pitch, cfg.language),
    ]
    if problems:
        heading = pitch.get("problems_heading") or word("The problem", pitch)
        parts.append(block("problems", heading, f'  <div class="problem-grid">{problems}</div>'))
    if steps:
        parts.append(block("how", word("How it works", pitch), f'  <ol class="steps">{steps}</ol>'))
    if caps:
        heading = pitch.get("capabilities_heading") or f"What {cfg.name} can do"
        if pitch.get("bilingual") and isinstance(heading, str):
            heading = {"sv": f"Det här kan {cfg.name}", "en": heading}
        parts.append(
            block(
                "caps",
                heading,
                f"  {both('p', word(BARS, pitch), sub)}\n"
                f'  <ul class="cap-list">{"".join(caps)}</ul>',
            )
        )
    if news:
        told = (
            ""
            if own_news
            else only_note(
                pitch, cfg.language, "Nyheterna står på engelska.", "The news is in Swedish."
            )
        )
        more = inline(word("All finished tasks" if own_news else "All changes", pitch))
        parts.append(
            block(
                "news",
                pitch.get("news_heading") or word("Latest news", pitch),
                f'  {told}\n  <ol class="news-list">{news}</ol>\n'
                f'  <p class="more"><a href="#changes">{more}</a></p>',
            )
        )
    parts.append(measures)
    if built:
        heading = pitch.get("built_on_heading") or word("Built on", pitch)
        parts.append(block("built", heading, f'  <ul class="built-list">{built}</ul>'))
    note = inline(pitch.get("note", ""))
    return f"""
<div class="pitch">{"".join(parts)}
<p class="honest">{note}
<a href="#overview">{inline(word("See the project status in detail", pitch))}</a>.</p>
</div>"""


CSS = asset("pitch.css")

FONTS = (
    '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
    "family=Archivo:wdth,wght@100..125,400..700&"
    'family=Source+Serif+4:ital,wght@1,400&display=swap">'
)
