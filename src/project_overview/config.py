"""The project's settings for the overview, read from overview.toml in the project root.

Everything that differs between projects lives here; the docs/ files hold the content.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_AREAS = {"app": "App", "backend": "Backend", "platform": "Platform", "docs": "Docs"}
DEFAULT_ROLES = {"user": "User", "developer": "Developer"}


@dataclass
class Config:
    root: Path
    name: str = "Project"
    language: str = "en"  # the language of the docs/ files: "en" or "sv"
    repo_url: str = ""  # e.g. https://github.com/owner/repo (links from the guide to files)
    branch: str = "main"
    areas: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_AREAS))
    roles: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_ROLES))
    catalogue: str = ""  # optional data catalogue (Markdown tables), e.g. docs/datakatalog.md
    catalogue_label: str = "data points"  # what one catalogue row is called on the page
    catalogue_name: str = "Name"  # heading of the catalogue's second column
    catalogue_row: str = "row"  # what one dot is, in "Each dot is one <row> in ..."
    catalogue_available: str = "available"  # the first bucket's word, e.g. "on board"
    images: str = ""  # optional glob of manifests to list container images from
    packages: str = ""  # optional glob of pyproject.toml files to list Python packages from

    @property
    def slug(self) -> str:
        return re.sub(r"[^a-z0-9]+", "-", self.name.lower()).strip("-") or "project"

    @property
    def blob_url(self) -> str:
        return f"{self.repo_url.rstrip('/')}/blob/{self.branch}/" if self.repo_url else ""


def load(root: Path) -> Config:
    path = root / "overview.toml"
    if not path.exists():
        raise SystemExit(f"{path} is missing: copy it from a new project (project-overview init)")
    data = tomllib.loads(path.read_text())
    project = data.get("project", {})
    sections = data.get("sections", {})
    cfg = Config(
        root=root,
        name=project.get("name", "Project"),
        language=project.get("language", "en"),
        repo_url=project.get("repo_url", ""),
        branch=project.get("branch", "main"),
        areas=data.get("areas") or dict(DEFAULT_AREAS),
        roles=data.get("usecases", {}).get("roles") or dict(DEFAULT_ROLES),
        catalogue=sections.get("catalogue", ""),
        catalogue_label=sections.get("catalogue_label", "data points"),
        catalogue_name=sections.get("catalogue_name", "Name"),
        catalogue_row=sections.get("catalogue_row", "row"),
        catalogue_available=sections.get("catalogue_available", "available"),
        images=sections.get("images", ""),
        packages=sections.get("packages", ""),
    )
    if cfg.language not in ("en", "sv"):
        raise SystemExit("overview.toml: language must be en or sv")
    for table in ("areas", "roles"):
        value = getattr(cfg, table)
        if not isinstance(value, dict) or not all(isinstance(v, str) for v in value.values()):
            raise SystemExit(f"overview.toml: [{table}] must map keys to labels")
    return cfg
