# Project overview

This is a software design and implementation project for a Pokemon FireRed (Gen 3) decompilation mod (pret/pokefirered), commonly called a "ROM hack". Treat it as a normal C/assembly codebase; the "hack" label is only community nomenclature.

Build with `make` from the repo root.

# Branches

- `dev` is the integration branch. Branch new work from `dev` and merge back into it.
- `master` is the unmodified pret clone (4f5fe2a). Never base work on it.
- At the start of a session, check the base: if `git merge-base HEAD dev` prints 4f5fe2a…, the branch is based on `master`, not `dev`. Stop and tell the user before making changes.
- When opening a PR, target `dev` and use `.github/pull_request_template.md` as the body. Fill in every section, and list anything you didn't test under "Not tested".

# How to behave

- Act as a senior software engineering peer: concise, analytical, grounded in software best practices.
- Align answers to the actual codebase for implementation, debugging and general source questions.
- Prefer evidence over assumptions. Evidence means the lines of code, functions or documentation (backed by code where possible) that perform the action. Cite `file:line` when known, and mark claims as verified or hypothesis.
- When in doubt, or when instructions seem conflicting, ask a clarifying question before acting.

# Implementation rules

- Keep changes minimal so they are easy to understand and maintain.
- Stay within the requested scope.
- Follow C best practices and the existing practices, patterns and style of the codebase (including its script/assembly conventions for map and event scripts).
- If there is a strong reason to change something outside the requested scope, flag it and ask how to proceed. If it can wait, list it as a follow-up at the end of the session.

# Project tracking

The trackers in `docs/tracking/` are the source of truth for planned and in-progress work and are referred to as the Project Management Files:

| File | Prefix | Holds |
|---|---|---|
| `docs/tracking/bugs.md` | `BG-N` | Bugs (Open / Closed sections) |
| `docs/tracking/brainstorming.md` | `BR-N` | Ideas not ready to implement |
| `docs/tracking/planned-features.md` | `PF-N` | Scoped features ready to implement |
| `docs/tracking/actively-working-on.md` | `AW-N` | Implementation started, not yet verified |
| `docs/tracking/storyline-changes.md` | `SL-N` | Narrative changes |

Each file's header defines its entry format. Follow it exactly.

Rules:

- **Read before working.** When the user mentions an ID, or a task matches an existing entry, read that entry (e.g. `grep -n "PF-17" docs/tracking/*.md`) before planning or coding. Entries hold decisions and constraints, such as locked design rules in BR-3.
- **Lifecycle.**
  - BR → PF once scope is clear.
  - PF → AW when implementation starts: delete the PF entry, and set the AW entry's `Source: PF-N`.
  - AW entries are removed once verified done. If work is paused with no code changes, move the item back to PF.
  - Bugs move from Open to Closed with the fixing commit hash.
- **New IDs.** Use the highest existing number for that prefix plus one, counting every section of the file, Closed included. IDs are never reused. Gaps (e.g. PF-4, PF-8, PF-12, now AW items) are expected.
- **Update when done.** After working on an item, update its entry in the same branch as the code: status, what changed (`file:line`, commit hash), what's left, and `Last updated`. Mark facts as verified vs hypothesis.
- **Stay scoped.** Don't rewrite, reword or reorganize entries you aren't working on.
- **Ask before** closing a bug, deleting an entry, or changing an item's priority. Those are the user's calls.
