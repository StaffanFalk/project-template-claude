# project-template-claude

A light way to run a hobby-scale software project together with Claude: one source of
truth in the repo, a generated overview page, and releases whose "done" can be checked.
First used in the Bellis boat-data project.

It has two parts:

| Part | What it is | How a project gets it |
|---|---|---|
| **The skeleton** | `docs/` files with their schema (roadmap, releases, issues, use cases, ADRs, users guide, requirements, pitch), `CLAUDE.md` with the working agreements, `overview.toml`, CI | copied once with `project-overview init` |
| **The generator** | `project-overview build`: the overview page with the project's status, release board, changelog, issues, decisions and the users guide | a dev dependency; improvements reach every project with one command |

The way of working itself (discuss first, "go", "Klart skepp", releases, DoD) is described
in `CLAUDE.md` of each new project, and in the Claude skills `project-process` and
`project-overview-site`.

## Start a new project

```bash
mkdir svampturen && cd svampturen && git init
uvx --from git+https://github.com/StaffanFalk/project-template-claude \
    project-overview init --name Svampturen --repo-url https://github.com/StaffanFalk/svampturen
uv sync
uv run project-overview build        # -> build/overview.html
```

Then, together with Claude:

1. Fill in `CLAUDE.md` (what the project is, architecture) and `overview.toml` (areas, roles).
2. Do T-2: agree release 1's goal, write it in `docs/releases.yaml`, break it into tasks
   with a Definition of Done and an estimate in `docs/roadmap.yaml`.
3. Write `docs/pitch.yaml` for the "About" tab.
4. Publish `build/overview.html` (Claude publishes it as an artifact at "Klart skepp").

`init` never overwrites: if a file already exists it stops and lists them, so it can also be
run in an existing repo (move the clashing files aside first).

## Take a newer generator

```bash
uv lock --upgrade-package project-overview && uv sync
```

The generator reads only the project's files; nothing in a project needs changing unless the
release notes below say so.

## What the generator reads

| File | Required | Shown as |
|---|---|---|
| `overview.toml` | yes | name, areas, use-case roles, optional sections |
| `docs/roadmap.yaml` | yes | summary, release board, changelog, board with search, dependency graph, decisions |
| `docs/releases.yaml` | yes | releases: summary, goal, acceptance, quality gates, progress |
| `docs/issues.yaml` | yes | issues with search and filters; open medium/high block a release |
| `docs/pitch.yaml` | yes | the "About" tab |
| `docs/pitch.sv.yaml` | no | the "About" tab in Swedish; changed together with `pitch.yaml` |
| `docs/users-guide.md` | yes | the "Users guide" tab |
| `docs/developers-guide.md` | – | the "Developers guide" tab |
| `docs/decisions/*.md` | – | ADR timeline (`0000-*` is the template and is skipped) |
| `docs/usecases.yaml`, `docs/testruns/*.yaml` | – | use cases and test runs |
| `docs/architecture.md` | – | Mermaid diagrams |
| a data catalogue, manifests, `pyproject.toml` files | – | if named in `overview.toml` `[sections]` |

The build stops with a clear message on a broken reference: an unknown id or area, a task in
the current release without a DoD or an estimate, a duplicate number, a missing date.

## Developing this repo

```bash
uv sync
uv run pytest && uv run ruff check . && uv run ruff format --check .
uv run project-overview init /tmp/demo --name Demo && uv run project-overview build --root /tmp/demo
```

Layout: `src/project_overview/` (`cli.py`, `build.py` the project status, `pitch.py` the About
tab, `guide.py` the guide tabs, `config.py` overview.toml, `assets/` CSS and JS,
`skeleton/` the files `init` copies; `_github` and `_gitignore` become `.github` and
`.gitignore`).

## Release notes

- **0.8.0** (2027-01-02) – `docs/pitch.yaml` can have a list of its own, `news` with `date` and
  `text`, and a `news_heading`. It is shown on the "About" tab instead of the finished items, in
  both languages when `docs/pitch.sv.yaml` has the same number of entries with a `text` each.
  From Hemmaserver. Nothing to change in existing projects.
- **0.7.0** (2027-01-01) – the "About" tab can be in Swedish and English: put the second
  language in `docs/pitch.sv.yaml` (or `pitch.en.yaml`, with `language = "sv"` under
  `[project]` in `overview.toml` when the project's own language is Swedish). It has the same
  fields and lists as `docs/pitch.yaml`, without `items` and `path`, and the build stops when
  a text is missing. On its own the page shows the project's language; a page around it that
  sets `data-lang` on `<html>`, as the pages at home do, chooses. The "About" tab follows dark
  mode, and the colours and the typeface are those of Hemliga sidor. Nothing to change in
  existing projects.
- **0.6.1** (2026-12-22) – any open task with `waits_for` is marked "Waits for you" and
  shown by the board's "Only what waits for the owner" filter, not only `needs-info` ones:
  a `review` task can wait for a test only the owner can make. From Varealla. Nothing to
  change in existing projects.
- **0.6.0** (2026-12-22) – a project can have a `docs/developers-guide.md` beside the users
  guide; it gets a tab of its own. A use case names its heading there with `dev_guide`
  (instead of, or as well as, `guide`), and the build checks it. Links within a guide and
  between the two now work on the page. From Varealla, T-73. Nothing to change in existing
  projects.
- **0.5.2** (2026-12-22) – `catalogue_available` is also used on the summary tile and in the
  "Data coverage" lead. Nothing to change in existing projects.
- **0.5.1** (2026-12-22) – `catalogue_row` and `catalogue_available` in `overview.toml`
  `[sections]`: the words of the data catalogue's dots on the About tab (Bellis: "reading"
  and "on board"). Nothing to change in existing projects.

- **0.5.0** (2026-12-22) – the board from the synthesis of the Villa project's and
  Bellis's ways of working (the workshop's `docs/proposal.md`, step 3): four columns (To
  do, Doing, Review, Done), short cards that open on a click and show their purpose on
  hover, a search over every task and field, a filter for what waits for the owner, ideas
  in a list below the board and dropped tasks folded away. New statuses `needs-info` and
  `review`; new optional fields `purpose`, `description`, `waits_for`, `touches`,
  `requires`, `suited_for`, `taken_by`, `owner_time` and `log` (see the schema in
  `docs/roadmap.yaml`). `waits_for` questions are nodes of their own in the dependency
  graph. `project-overview task move T-21 doing --agent NAME` moves a task without
  touching the rest of the file. Two tasks with the same number stop the build, which
  names the next free one. Nothing to change in existing projects; a new project is made
  from `template-workflow`, and `init` is kept only until every project has moved.

- **0.4.0** (2026-12-08) – every release that is not done gets the To do / Doing / Done
  board in "Releases", a planned one too, so that the next release can be followed while
  it is prepared. Nothing to change in existing projects.
- **0.3.0** (2026-12-08) – `screenshots` in `docs/pitch.yaml`: a row of product pictures
  (phone screenshots) under the hero in the "About" tab, each with a caption. The build
  copies them next to `overview.html`, like the video; publish them together. Nothing to
  change in existing projects.
- **0.2.0** (2026-12-07) – `hero_video` in `docs/pitch.yaml`: a short demo video in the
  "About" tab. The build copies the file next to `overview.html`; publish both. Nothing to
  change in existing projects.
- **0.1.0** (2026-12-07) – extracted from Bellis: skeleton, `init` and `build`.
