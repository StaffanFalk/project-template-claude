# {{NAME}}

One paragraph: what {{NAME}} is, who it is for, and who works on it.
Optimise for clarity and maintainability over cleverness.

## Architecture

*To be written: the parts of the system and how they talk to each other (a small ASCII or
Mermaid diagram; the diagrams for the overview page go in `docs/architecture.md`). Record
each significant choice as an ADR in `docs/decisions/`.*

## Repository layout

```
docs/users-guide.md      users guide: install, everyday use, upgrade, troubleshoot (entry point to all docs)
docs/requirements.md     what is needed before installing or using it
docs/roadmap.yaml        features, decisions and ideas with status, T-<nr> (source for the overview)
docs/releases.yaml       releases: summary, goal, acceptance test; the quality gates of every release
docs/issues.yaml         known bugs, limitations and hardware faults, I-<nr>
docs/usecases.yaml       use cases per role, UC-<nr>: the function tests of a release
docs/testruns/           one YAML per test run of the use cases (<date>.yaml), kept as history
docs/decisions/          architecture decision records (ADRs), NNNN-title.md
docs/architecture.md     Mermaid diagrams for the overview page
docs/pitch.yaml          plain-language copy for the overview's "About" tab (no status claims)
overview.toml            the overview's settings: name, areas, roles, optional sections
```

## Commands

```bash
uv sync                                  # install the tools
uv run project-overview build            # build/overview.html (also validates the docs/ files)
uv run ruff check . && uv run ruff format .
uv run pytest
uv lock --upgrade-package project-overview   # take the newest overview generator
```

## Conventions

- All documentation in English.
- Summary first, details after; lists and tables over walls of text.
- *Project-specific conventions (languages, style, testing) go here.*

## Working agreements for Claude

- **Two modes: discussion and work.**
  - *Discussion:* when the owner says so, or when a request is a question ("vad tror du?"),
    only read, analyse and propose: build nothing, commit nothing until they say "go".
  - *Work:* after "go <task>" or "vi kör <task>" (e.g. "go T-12"; a bare "go" means the
    thing just discussed), carry the task out, committing and pushing along the way.
  - A new task always starts with a go: between tasks, propose but do not start anything.
    Small fixes found along the way (a typo, a broken link) need no go.
  - Anything that cannot be undone (wiping, restoring, deleting data, publishing) always
    needs an explicit yes.
  - **"Klart skepp"** wraps up: add the time to `spent`, commit what is left, push, rebuild
    and republish the overview, and update the chat project's copy of this file if it changed.
- **A goal per session (optional).** If the owner names one, keep to it and say so when the
  work drifts. If not, propose the next tasks in the release's order.
- **Ask when something is unclear** until we agree on what to build.
- Propose a short plan before larger changes; keep changes small and reviewable.
- Do not add new dependencies without saying why.
- Record significant decisions as a new ADR in `docs/decisions/`.
- Update this file when architecture or conventions change.
- Update `docs/roadmap.yaml` in the same commit as the work it describes (status, `done`
  date, new items). Every item has a number: T-<nr> (a new one takes the highest nr + 1), so
  "go T-12" and "go its-id" mean the same task. Give user-visible items a plain `summary`.
- Record bugs, limitations and hardware faults in `docs/issues.yaml` (I-<nr>) instead of as
  roadmap ideas, and update them in the same commit as a fix or workaround.
  Roadmap = what to build; issues = what is wrong.
- When a script or command is added or changes, update `docs/users-guide.md` in the same
  commit, and keep `docs/usecases.yaml` in step with the guide (UC-<nr>). Test detail stays
  in the use cases and `docs/testruns/`; the guide keeps short "It worked if" lines.
- Every item in the current release has a Definition of Done (`dod`, checks prefixed
  "[x] " when met) and an `estimate` (hands-on hours). At each "Klart skepp", add the time
  worked to the task's `spent`; time outside tasks goes to the release's `accounts`
  (architecture, issues, process). Never change an estimate afterwards without agreeing.
- Work towards the current release in `docs/releases.yaml`. New ideas get no release unless
  the owner pulls them in. A release is done only when its quality gates hold and its
  acceptance test has passed; then tag `v<nr>.0`.
