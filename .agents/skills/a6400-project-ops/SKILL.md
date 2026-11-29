---
name: a6400-project-ops
description: Manage work in A6400-Extra-Menu by loading minimal handoff context, enforcing evidence and hardware boundaries, gating QEMU/build/flash work, and updating the project record. Use for any task touching this repository, MTF2 touch, firmware, QEMU, builds, deployment, audits, or handoff maintenance.
metadata:
  project: "A6400-Extra-Menu"
---

# A6400 Project Ops

Use this skill for any work whose scope is the A6400-Extra-Menu repository,
including source changes, native touch, firmware analysis, QEMU, packaging,
deployment, audits, and documentation.

## Bootstrap

1. Read repository `AGENTS.md`.
2. Read `docs/handoff/README.md` and `docs/handoff/CURRENT.md`.
3. Load only the 1–2 topic documents required by the task.
4. Use `docs/handoff/NEW-SESSION-PROMPT.md` as the canonical new-session
   prompt, or generate a filled context with:

```powershell
pwsh -NoProfile -File tools/new_handoff_session.ps1 `
  -Task "<task>" `
  -Topics <comma-separated-topics>
```

5. Before editing or operating hardware, state:
   - the task boundary;
   - the current baseline;
   - what is known versus assumed;
   - whether the current request authorizes QEMU, camera read-only access,
     camera writes, mode switching, or flashing.

Do not load `docs/handoff/archive/` or a full serial log unless the current
question requires a specific historical fact.

## Non-Negotiable Boundaries

- Do not modify these frozen UI files without explicit user authorization:
  - `camera/film_menu.c`
  - `camera/film_native_view.c`
  - `camera/film_native_ui_trial3.c`
- Do not use destructive Git or cleanup operations on the user's dirty worktree.
- Do not treat deployment success, USB re-enumeration, or QEMU behavior as
  equivalent to physical-camera cold-boot verification.
- Do not retry known dangerous paths such as `EventManager::push`,
  `0x15010052`, `0x15010102`, or jumps into the middle of an existing function.
- Do not claim a setting was committed because it moved highlight or changed
  node selected state.
- Do not claim hardware, flashing, or cold-boot success without matching
  current-request authorization and runtime evidence.
- Do not create new root-level build or log artifacts; use `artifacts/`.

## Workflow Selection

### Analysis or diagnosis

- Remain read-only unless the user explicitly requests a change.
- Separate static firmware evidence, host evidence, QEMU evidence, physical
  read-only evidence, and physical cold-boot evidence.
- Record exact module hashes, RVAs, object offsets, and unknown coverage.

### Code change

- Identify one hypothesis before editing.
- Read the relevant topic document under `docs/handoff/`.
- Preserve ABI, pinning, validation, and rollback boundaries.
- Run the narrowest relevant tests, then the project entry tests required by
  the touched subsystem.
- Rebuild and compare hashes when validating a rollback or binary patch.

### QEMU

- Check for an existing instance before starting another.
- Use the local captured firmware inputs and record their hashes.
- Compare stock versus hooked QEMU when the question is whether behavior is
  native or introduced by the hook.
- Treat HTTP input acceptance as transport success, not business success.

### Build, deploy, or flash

- Build production 6-tab and QEMU 7-tab outputs separately.
- Keep failed packages and their logs.
- A production candidate requires a fresh independent audit of its exact file
  hashes before physical flashing.
- Physical writes, service mode, USB mode changes, and cold boot require
  explicit authorization in the current request.

### Audit

- Use a new independent subagent when the user asks for audit.
- Give the auditor a self-contained work order with absolute candidate paths,
  expected hashes, exact checks and commands, one allowed report path, and the
  only valid verdicts: `ALLOW_FLASH`, `ALLOW_FLASH_WITH_LIMITATIONS`, or
  `REJECT`.
- State explicitly that the auditor must execute the checks instead of
  restating rules or waiting for another prompt.
- Audit the current package hashes, patch boundaries, package contents, frozen
  UI status, tests, and unknown risks.
- Reject an "audit" response that contains no executed command results, hash
  evidence, confirmed/unconfirmed facts, limitations, and residual risks.
- Any code or package change after the audit invalidates that audit.

## Evidence Discipline

Use the project evidence ladder:

```text
user observation
static/source
host test
stock QEMU
hooked QEMU
physical read-only
physical write + cold boot
```

Keep facts, inferences, and unknowns distinct. Preserve failed logs and
packages. When evidence is incomplete, report the limitation rather than filling
the gap with an implementation guess.

For detailed change, QEMU, release, and audit gates, read
[references/session-and-change-gates.md](references/session-and-change-gates.md)
only when the task reaches that phase.

## Finish and Handoff

Before ending material work:

1. Update `docs/handoff/CURRENT.md`.
2. Update only the affected topic documents.
3. Append a short entry to `docs/handoff/LEDGER.md`.
4. Record new evidence paths and hashes in `docs/handoff/EVIDENCE.md`.
5. State what remains unverified.

Do not copy full logs, long reasoning, or the entire version history into
`CURRENT.md`.

