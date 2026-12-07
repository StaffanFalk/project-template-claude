"""The "Users guide" tab of the project overview, rendered from docs/users-guide.md.

Headings get ids prefixed with "g-" so the page can tell guide anchors from the project
view's. Relative links to other repo files point at the file on GitHub, since the page
is published on its own. Used by project_overview.build.
"""

from __future__ import annotations

import html
import re
from pathlib import Path, PurePosixPath

import mistune

from project_overview.assets import asset

REPO_URL = ""  # set from overview.toml by project_overview.build.configure()
GUIDE = "docs/users-guide.md"

esc = html.escape


def slug(text: str) -> str:
    plain = html.unescape(re.sub(r"<[^>]+>", "", text)).lower()
    return "g-" + re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


class GuideRenderer(mistune.HTMLRenderer):
    def __init__(self) -> None:
        super().__init__(escape=True)
        self.toc: list[tuple[str, str]] = []
        self.seen: set[str] = set()

    def heading(self, text: str, level: int, **attrs) -> str:
        hid, n = slug(text), 2
        while hid in self.seen:
            hid, n = f"{slug(text)}-{n}", n + 1
        self.seen.add(hid)
        if level == 2:
            self.toc.append((hid, re.sub(r"<[^>]+>", "", text)))
        level = min(level + 1, 6)  # the page's own h1/h2 sit above the guide
        return f'<h{level} id="{hid}">{text}</h{level}>\n'

    def link(self, text: str, url: str, title: str | None = None) -> str:
        if not re.match(r"^(https?:|mailto:|#)", url):
            path, _, frag = url.partition("#")
            target = PurePosixPath(GUIDE).parent / path
            parts: list[str] = []
            for p in target.parts:
                if p == "..":
                    parts.pop()
                elif p != ".":
                    parts.append(p)
            rel = "/".join(parts) + (f"#{frag}" if frag else "")
            url = REPO_URL + rel if REPO_URL else rel
        return super().link(text, url, title)


def toc_nav(links: str) -> str:
    """The sticky "Contents" menu of a view: one button, the list folds out (TOC_JS)."""
    return (
        '<nav class="sections"><div class="toc-bar">'
        '<button type="button" class="toc-btn" aria-expanded="false">Contents ▾</button>'
        f'<span class="toc-cur"></span></div><div class="toc-list" hidden>{links}</div></nav>'
    )


def section_guide(root: Path) -> str:
    renderer = GuideRenderer()
    md = mistune.create_markdown(renderer=renderer, plugins=["table"])
    text = (root / GUIDE).read_text()
    text = re.sub(r"\A# .*\n", "", text)  # the tab has its own title
    # GitHub renders an escaped pipe inside a table cell's code as "|"; mistune keeps "\\|".
    body = md(text).replace("\\|", "|")
    toc = "".join(f'<a href="#{hid}">{esc(t)}</a>' for hid, t in renderer.toc)
    return f"""
<header><h1>Users guide</h1>
<div class="rev">How to do common things, upgrade and troubleshoot. From
<code>{GUIDE}</code>.</div></header>
{toc_nav(toc)}
<main class="guide">{body}</main>"""


CSS = asset("guide.css")
