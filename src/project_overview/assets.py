"""The page's stylesheets and scripts, kept as plain files in the package's assets/."""

from importlib.resources import files


def asset(name: str) -> str:
    """The text of assets/<name>, inlined into the page at build time."""
    return (files("project_overview") / "assets" / name).read_text()
