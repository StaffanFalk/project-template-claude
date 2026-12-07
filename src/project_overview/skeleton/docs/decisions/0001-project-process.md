# 0001 — Run the project with the project process

Date: {{DATE}} · Status: accepted

## Context
A hobby-scale project worked on by one person together with Claude needs a light way to
keep track of what to build, what is wrong, why things were chosen and when something is
done, without a separate tool to keep in sync.

## Decision
The repo is the single source: `docs/roadmap.yaml` (T-<nr>), `docs/issues.yaml` (I-<nr>),
`docs/releases.yaml`, `docs/usecases.yaml` (UC-<nr>), ADRs in `docs/decisions/` and a
task-oriented users guide. A generated overview page (`project-overview build`) shows the
status. Work follows the working agreements in CLAUDE.md: discuss first, "go <task>" to
act, "Klart skepp" to wrap up.

## Consequences
Every change to what is built or what is wrong is a commit. The overview build validates
the files, so broken references are caught in CI.
