"""The guide tabs of the project overview: docs/users-guide.md, and docs/developers-guide.md
when the project has one.

Headings get ids with the guide's own prefix, so the page can tell the guides' anchors from
each other and from the project view's. A link within a guide or to the other guide goes to
that heading on the page; other relative links point at the file on GitHub, since the page is
published on its own. Used by project_overview.build.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import mistune

from project_overview.assets import asset

REPO_URL = ""  # set from overview.toml by project_overview.build.configure()


@dataclass(frozen=True)
class Guide:
    path: str
    title: str
    lead: str
    view: str  # the tab's anchor, and view-<view> its element
    prefix: str  # of the ids of its headings (view.js knows them)


USERS = Guide(
    "docs/users-guide.md",
    "Users guide",
    "How to do common things, upgrade and troubleshoot.",
    "guide",
    "g-",
)
DEVELOPERS = Guide(
    "docs/developers-guide.md",
    "Developers guide",
    "How to set up, build, test and release.",
    "devguide",
    "dg-",
)

esc = html.escape


def guides(root: Path) -> list[Guide]:
    """The guides the project has; the users guide is required, the developers guide optional."""
    return [USERS] + ([DEVELOPERS] if (root / DEVELOPERS.path).exists() else [])


def headings(root: Path, guide: Guide) -> list[str]:
    path = root / guide.path
    if not path.exists():
        return []
    return [m.strip() for m in re.findall(r"^#{1,6}\s+(.+)$", path.read_text(), re.M)]


def slug(text: str, guide: Guide = USERS) -> str:
    plain = html.unescape(re.sub(r"<[^>]+>", "", text)).lower()
    return guide.prefix + re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


def github_anchor(text: str) -> str:
    """The anchor GitHub gives a heading, which is what links in the file use."""
    return re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-")


class GuideRenderer(mistune.HTMLRenderer):
    def __init__(self, guide: Guide, anchors: dict[str, dict[str, str]]) -> None:
        super().__init__(escape=True)
        self.guide = guide
        self.anchors = anchors  # guide path -> GitHub anchor -> id on the page
        self.toc: list[tuple[str, str]] = []
        self.seen: set[str] = set()

    def heading(self, text: str, level: int, **attrs) -> str:
        base = slug(text, self.guide)
        hid, n = base, 2
        while hid in self.seen:
            hid, n = f"{base}-{n}", n + 1
        self.seen.add(hid)
        if level == 2:
            self.toc.append((hid, re.sub(r"<[^>]+>", "", text)))
        level = min(level + 1, 6)  # the page's own h1/h2 sit above the guide
        return f'<h{level} id="{hid}">{text}</h{level}>\n'

    def link(self, text: str, url: str, title: str | None = None) -> str:
        if not re.match(r"^(https?:|mailto:)", url):
            path, _, frag = url.partition("#")
            target = PurePosixPath(self.guide.path).parent / path
            parts: list[str] = []
            for p in target.parts:
                if p == "..":
                    parts.pop()
                elif p != ".":
                    parts.append(p)
            rel = "/".join(parts) if path else self.guide.path
            on_page = next((g for g in (USERS, DEVELOPERS) if g.path == rel), None)
            if on_page and rel in self.anchors:
                # An unknown heading opens the guide from the top.
                url = "#" + self.anchors[rel].get(frag, on_page.view)
            else:
                rel += f"#{frag}" if frag else ""
                url = REPO_URL + rel if REPO_URL else rel
        return super().link(text, url, title)


def toc_nav(links: str) -> str:
    """The sticky "Contents" menu of a view: one button, the list folds out (TOC_JS)."""
    return (
        '<nav class="sections"><div class="toc-bar">'
        '<button type="button" class="toc-btn" aria-expanded="false">Contents ▾</button>'
        f'<span class="toc-cur"></span></div><div class="toc-list" hidden>{links}</div></nav>'
    )


def section_guide(root: Path, guide: Guide = USERS) -> str:
    anchors = {
        g.path: {github_anchor(h): slug(h, g) for h in reversed(headings(root, g))}
        for g in guides(root)
    }
    renderer = GuideRenderer(guide, anchors)
    md = mistune.create_markdown(renderer=renderer, plugins=["table"])
    text = (root / guide.path).read_text()
    text = re.sub(r"\A# .*\n", "", text)  # the tab has its own title
    # GitHub renders an escaped pipe inside a table cell's code as "|"; mistune keeps "\\|".
    body = md(text).replace("\\|", "|")
    toc = "".join(f'<a href="#{hid}">{esc(t)}</a>' for hid, t in renderer.toc)
    return f"""
<header><h1>{guide.title}</h1>
<div class="rev">{guide.lead} From
<code>{guide.path}</code>.</div></header>
{toc_nav(toc)}
<main class="guide">{body}</main>"""


CSS = asset("guide.css")
