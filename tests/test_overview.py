"""The skeleton must build, and the build must catch broken references."""

from pathlib import Path

import pytest

from project_overview import build, cli


@pytest.fixture
def project(tmp_path: Path) -> Path:
    cli.init(tmp_path, "Svampturen", "https://github.com/owner/svampturen")
    return tmp_path


def test_init_writes_the_skeleton(project: Path) -> None:
    for rel in (
        "CLAUDE.md",
        "overview.toml",
        ".gitignore",
        ".github/workflows/ci.yml",
        "docs/roadmap.yaml",
        "docs/releases.yaml",
        "docs/issues.yaml",
        "docs/usecases.yaml",
        "docs/pitch.yaml",
        "docs/users-guide.md",
        "docs/decisions/0001-project-process.md",
    ):
        assert (project / rel).is_file(), rel
    text = (project / "CLAUDE.md").read_text()
    assert "Svampturen" in text and "{{" not in text


def test_init_refuses_to_overwrite(project: Path) -> None:
    with pytest.raises(SystemExit):
        cli.init(project, "Svampturen", "")


def test_skeleton_builds(project: Path) -> None:
    out = project / "build/overview.html"
    build.build(project, out)
    page = out.read_text()
    assert "Svampturen – project overview" in page
    assert "About Svampturen" in page
    assert 'id="release-1"' in page
    assert "T-2" in page
    assert "https://github.com/owner/svampturen/blob/main/docs/requirements.md" in page
    assert "0000" not in page.split('id="decisions"')[1].split("</section>")[0]


def test_unknown_area_is_caught(project: Path) -> None:
    roadmap = project / "docs/roadmap.yaml"
    roadmap.write_text(roadmap.read_text().replace("area: docs", "area: nowhere"))
    with pytest.raises(SystemExit, match="nowhere"):
        build.build(project, project / "build/overview.html")


def test_current_release_task_needs_a_dod(project: Path) -> None:
    roadmap = project / "docs/roadmap.yaml"
    text = roadmap.read_text()
    start = text.index("    dod:\n      - docs/releases.yaml")
    roadmap.write_text(text[:start])
    with pytest.raises(SystemExit, match="no dod"):
        build.build(project, project / "build/overview.html")


def test_optional_files_may_be_missing(project: Path) -> None:
    (project / "docs/usecases.yaml").unlink()
    (project / "docs/architecture.md").unlink()
    build.build(project, project / "build/overview.html")
    page = (project / "build/overview.html").read_text()
    assert 'href="#usecases"' not in page and 'href="#architecture"' not in page


def test_hero_video_is_shown_and_copied(project: Path) -> None:
    media = project / "docs/media"
    media.mkdir()
    (media / "demo.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42")
    pitch = project / "docs/pitch.yaml"
    pitch.write_text(pitch.read_text() + "hero_video: docs/media/demo.mp4\n")
    out = project / "build/overview.html"
    build.build(project, out)
    page = out.read_text()
    assert '<source src="demo.mp4" type="video/mp4">' in page
    assert (project / "build/demo.mp4").is_file()


def test_hero_video_must_exist(project: Path) -> None:
    pitch = project / "docs/pitch.yaml"
    pitch.write_text(pitch.read_text() + "hero_video: docs/media/missing.mp4\n")
    with pytest.raises(SystemExit, match="does not exist"):
        build.build(project, project / "build/overview.html")


def test_screenshots_are_shown_and_copied(project: Path) -> None:
    media = project / "docs/media"
    media.mkdir()
    (media / "start.png").write_bytes(b"\x89PNG\r\n")
    pitch = project / "docs/pitch.yaml"
    pitch.write_text(
        pitch.read_text()
        + "screenshots:\n  - path: docs/media/start.png\n    caption: The start page\n"
    )
    out = project / "build/overview.html"
    build.build(project, out)
    page = out.read_text()
    assert '<img src="start.png" alt="The start page"' in page
    assert "<figcaption>The start page</figcaption>" in page
    assert (project / "build/start.png").is_file()


def test_screenshot_must_be_an_image(project: Path) -> None:
    (project / "docs/notes.txt").write_text("x")
    pitch = project / "docs/pitch.yaml"
    pitch.write_text(pitch.read_text() + "screenshots:\n  - path: docs/notes.txt\n")
    with pytest.raises(SystemExit, match="must be a .png"):
        build.build(project, project / "build/overview.html")


def test_planned_release_has_a_board(project: Path) -> None:
    releases = project / "docs/releases.yaml"
    releases.write_text(
        releases.read_text()
        + """
  - nr: 2
    name: Second release
    status: planned
    goal: More.
    acceptance: ["It works."]
"""
    )
    roadmap = project / "docs/roadmap.yaml"
    roadmap.write_text(
        roadmap.read_text()
        + """
  - id: later-thing
    nr: 3
    title: A later thing
    kind: feature
    area: docs
    status: planned
    release: 2
"""
    )
    out = project / "build/overview.html"
    build.build(project, out)
    release_2 = out.read_text().split('id="release-2"')[1].split('<div class="rel"')[0]
    assert 'class="rboard"' in release_2
    assert "A later thing" in release_2 and "To do" in release_2
