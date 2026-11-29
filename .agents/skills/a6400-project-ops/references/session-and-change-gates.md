# Session and Change Gates

Read only the section needed by the current phase.

## Analysis Gate

Before making a claim:

- identify target model, firmware, production variant, and branch;
- verify module SHA-256 and module load base;
- express native addresses as module base plus RVA;
- verify function/prologue/Thumb bits;
- record object layout and field meaning;
- distinguish direct observation from inferred behavior;
- name the exact unresolved question.

If the task is diagnosis only, do not implement unless the user also asks for a
fix.

## Change Gate

Before editing:

- state the single hypothesis being tested;
- list the minimal files expected to change;
- confirm frozen UI files are outside scope;
- identify tests and runtime evidence that can falsify the hypothesis;
- define a safe failure path.

After editing:

- inspect the diff rather than assuming the patch applied as intended;
- run focused tests;
- preserve ABI and validation checks;
- rebuild expected hashes when working on rollback or binary-patch work;
- report unverified behavior explicitly.

## QEMU Gate

Before launch:

- check whether an instance already exists;
- identify the exact hook and firmware-library hashes;
- identify run directory and port;
- know whether stock or hooked behavior is required.

During use:

- use the panel headers required by the harness;
- pair input requests with screenshots or state reads;
- do not infer completion from HTTP 200 alone;
- do not poll unchanged state indefinitely.

After use:

- preserve serial logs, screenshots, input sequence, and hashes;
- state machine, mode, and menu level.

## Build Gate

Before build:

- confirm source baseline;
- confirm production/QEMU tab count;
- confirm UI hashes remain frozen;
- confirm no known-dangerous control-flow path was reintroduced;
- confirm artifact path uses `artifacts/`.

After build:

- run the relevant tests;
- compute package, hook, tar, UI, manifest, and bootstrap hashes;
- retain the build record;
- identify all unverified runtime claims.

## Deploy Gate

Physical mutation requires explicit current-request authorization.

Before deployment:

- fresh independent audit of the exact candidate hashes;
- recovery markers and rollback path ready;
- camera mode and USB state cross-checked;
- candidate is production 6-tab, not QEMU 7-tab;
- expected package id and hashes recorded.

After deployment:

- remove USB;
- power off and remove battery long enough for a true cold boot;
- verify package readback and cold-boot behavior;
- test only the behaviors included in the user's requested scope.

## Audit Gate

Delegate audits as a self-contained work order. Include absolute paths to the
candidate and baseline, expected identities, the exact checks and commands, the
single report path the auditor may write, and an explicit instruction to execute
immediately rather than repeat project rules or ask for the task again.

An independent auditor must:

- not assume the main agent's conclusion is correct;
- inspect current files and hashes;
- verify RVAs, entry bytes, object/vtable guards, and patch boundaries;
- compare package members before/after;
- verify frozen UI hashes;
- run the relevant tests and prove a source rebuild matches the candidate;
- list confirmed facts, unconfirmed facts, limitations, and residual risks.

Accept only `ALLOW_FLASH`, `ALLOW_FLASH_WITH_LIMITATIONS`, or `REJECT`, backed by
executed command results. A response that only says the rules were loaded is not
an audit; re-dispatch with a narrower work order.

If the audited hash changes, discard the audit result.

## Closeout Gate

At the end of material work:

- update `CURRENT.md`;
- update only affected topic docs;
- append `LEDGER.md`;
- add new evidence paths to `EVIDENCE.md`;
- mention any files or hardware left changed;
- provide the next safe verification step.

