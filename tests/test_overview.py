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


EXTRA_TASKS = """
  - id: ask-the-owner
    nr: 3
    title: A task that waits for the owner
    kind: feature
    area: docs
    status: needs-info
    purpose: Find out what the owner wants.
    waits_for: ["Which colour?"]
    log: ["2026-12-22: asked by mail"]

  - id: under-review
    nr: 4
    title: A task under review
    kind: feature
    area: docs
    status: review
    waits_for: ["A test on the phone"]

  - id: given-up
    nr: 5
    title: A dropped task
    kind: idea
    area: docs
    status: dropped
    note: Not worth it, because of zebras.

  - id: someday
    nr: 6
    title: Some idea
    kind: idea
    area: docs
    status: idea
"""


def test_board_has_four_columns_ideas_and_dropped(project: Path) -> None:
    roadmap = project / "docs/roadmap.yaml"
    roadmap.write_text(roadmap.read_text() + EXTRA_TASKS)
    out = project / "build/overview.html"
    build.build(project, out)
    board = out.read_text().split('<section id="board">')[1].split("</section>")[0]
    columns = board.split('<div class="board">')[1].split("</div>\n")[0]
    for label in ("To do", "Doing", "Review", "Done"):
        assert f">{label}</span>" in columns
    assert columns.count('class="col"') == 4
    assert "Waits for you" in board and "Which colour?" in board
    # A review task that waits for the owner is marked and counted too.
    assert "Only what waits for the owner\n(2)" in board
    assert 'id="item-under-review" data-status="review" data-waits ' in board
    assert "Find out what the owner wants." in board  # shown on hover and click
    assert "Dropped (1)" in board and "zebras" in board  # folded, but searchable
    assert "Ideas <span" in board and "Some idea" in board
    assert 'id="board-search"' in board
    assert 'data-search="t-5 ' in board  # every field is searchable
    assert "Owner: Which colour?" in out.read_text()  # a node of its own in the graph


def test_needs_info_needs_questions(project: Path) -> None:
    roadmap = project / "docs/roadmap.yaml"
    roadmap.write_text(
        roadmap.read_text() + EXTRA_TASKS.replace('    waits_for: ["Which colour?"]\n', "")
    )
    with pytest.raises(SystemExit, match="no waits_for"):
        build.build(project, project / "build/overview.html")


def test_duplicate_number_names_the_next_free_one(project: Path) -> None:
    roadmap = project / "docs/roadmap.yaml"
    roadmap.write_text(roadmap.read_text() + EXTRA_TASKS.replace("nr: 6", "nr: 5"))
    with pytest.raises(SystemExit, match="T-6"):
        build.build(project, project / "build/overview.html")


def test_task_move_keeps_the_file(project: Path) -> None:
    roadmap = project / "docs/roadmap.yaml"
    roadmap.write_text(roadmap.read_text() + EXTRA_TASKS)
    before = roadmap.read_text()
    cli.main(["task", "move", "T-4", "doing", "--agent", "claude", "--root", str(project)])
    after = roadmap.read_text()
    assert "    status: doing\n    taken_by: claude\n" in after
    assert (
        after.replace("    status: doing\n    taken_by: claude\n", "    status: review\n") == before
    )
    cli.main(["task", "move", "T-4", "done", "--root", str(project)])
    assert "    status: done\n    done: " in roadmap.read_text()
    build.build(project, project / "build/overview.html")
    with pytest.raises(SystemExit, match="--agent"):
        cli.main(["task", "move", "T-6", "doing", "--root", str(project)])


DEV_USECASE = """usecases:
  - id: run-it
    nr: 1
    title: Run it
    role: developer
    status: available
    kind: manual
    dev_guide: "{heading}"
    expected: It runs.
"""


def add_developers_guide(project: Path, heading: str = "Run the app") -> None:
    (project / "docs/developers-guide.md").write_text(
        "# Developers guide\n\nFor use, see [the guide](users-guide.md#1-everyday-use).\n\n"
        "## Build: step 1\n\nThen [run it](#run-the-app) or [other](#nowhere).\n\n"
        "## Run the app\n\n[Requirements](requirements.md)\n"
    )
    (project / "docs/usecases.yaml").write_text(DEV_USECASE.format(heading=heading))


def test_no_developers_guide_no_tab(project: Path) -> None:
    out = project / "build/overview.html"
    build.build(project, out)
    page = out.read_text()
    assert 'data-view="guide"' in page and 'data-view="devguide"' not in page
    assert 'id="view-devguide"' not in page


def test_developers_guide_has_a_tab(project: Path) -> None:
    add_developers_guide(project)
    out = project / "build/overview.html"
    build.build(project, out)
    page = out.read_text()
    assert '<a href="#devguide" data-view="devguide">Developers guide</a>' in page
    view = page.split('id="view-devguide"')[1]
    assert '<h3 id="dg-run-the-app">' in view
    assert '<a href="#dg-run-the-app">run it</a>' in view
    assert '<a href="#g-1-everyday-use">the guide</a>' in view
    assert '<a href="#devguide">other</a>' in view
    assert "blob/main/docs/requirements.md" in view
    assert 'Developers guide: <a href="#dg-run-the-app">' in page


def test_dev_guide_heading_must_exist(project: Path) -> None:
    add_developers_guide(project, heading="Nowhere")
    with pytest.raises(SystemExit, match="dev_guide heading 'Nowhere'"):
        build.build(project, project / "build/overview.html")


def test_available_use_case_needs_a_guide(project: Path) -> None:
    add_developers_guide(project)
    path = project / "docs/usecases.yaml"
    path.write_text(path.read_text().replace('    dev_guide: "Run the app"\n', ""))
    with pytest.raises(SystemExit, match="no guide or dev_guide"):
        build.build(project, project / "build/overview.html")


def test_pitch_in_two_languages(project: Path) -> None:
    (project / "docs/pitch.yaml").write_text(
        "headline: Hello\nproblems:\n  - {title: One, text: First}\n"
    )
    swedish = project / "docs/pitch.sv.yaml"
    swedish.write_text("headline: Hej\nproblems:\n  - {title: Ett, text: Det första}\n")
    build.build(project, project / "build/overview.html")
    page = (project / "build/overview.html").read_text()
    assert '<h1 lang="sv">Hej</h1><h1 lang="en">Hello</h1>' in page
    assert '<h3 lang="sv">Ett</h3><h3 lang="en">One</h3>' in page
    assert '<p lang="sv" class="only">Den här delen finns bara på engelska.</p>' in page
    assert '<html lang="en">' in page


def test_pitch_translation_must_be_whole(project: Path) -> None:
    (project / "docs/pitch.yaml").write_text("headline: Hello\nlead: More\n")
    swedish = project / "docs/pitch.sv.yaml"
    swedish.write_text("headline: Hej\n")
    with pytest.raises(SystemExit, match="lead must be in both"):
        build.build(project, project / "build/overview.html")
    swedish.write_text("headline: Hej\nlead: Mer\nsteps:\n  - {title: Ett, text: Ett}\n")
    with pytest.raises(SystemExit, match="steps has 1 entries, not 0"):
        build.build(project, project / "build/overview.html")


def test_pitch_news_of_its_own(project: Path) -> None:
    pitch = project / "docs/pitch.yaml"
    pitch.write_text(
        "headline: Hello\nnews_heading: Changes\nnews:\n"
        "  - {date: 2026-01-01, text: Older}\n  - {date: 2026-02-03, text: Newer}\n"
    )
    swedish = project / "docs/pitch.sv.yaml"
    swedish.write_text(
        "headline: Hej\nnews_heading: Ändringar\nnews:\n  - text: Äldre\n  - text: Nyare\n"
    )
    build.build(project, project / "build/overview.html")
    page = (project / "build/overview.html").read_text()
    assert '<h2 lang="sv">Ändringar</h2><h2 lang="en">Changes</h2>' in page
    assert '<span lang="sv">Nyare</span><span lang="en">Newer</span>' in page
    assert page.index(">Newer<") < page.index(">Older<")
    assert "Nyheterna står på engelska" not in page

    swedish.write_text("headline: Hej\nnews_heading: Ändringar\nnews:\n  - text: Äldre\n")
    with pytest.raises(SystemExit, match="news has 1 entries, not 2"):
        build.build(project, project / "build/overview.html")
    pitch.write_text("headline: Hello\nnews:\n  - {date: soon, text: Newer}\n")
    with pytest.raises(SystemExit, match="needs a date"):
        build.build(project, project / "build/overview.html")
