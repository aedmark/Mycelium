# Documentation map

This directory stores durable project knowledge. Give each fact an authoritative home and link to it from other documents.

## 3x manual

The [manual](manual.html) gives users and maintainers a tour of Mycelium through **What**, **How**, and **Why**.
Edit [mycelium.manual.json](mycelium.manual.json) for manual changes. Keep entry IDs stable, cite repository evidence,
and distinguish recorded rationale, observation, inference, and external sources using `why_basis`.
Use the detailed records below for contracts, current state, and history.

Run these commands from the repository root:

```sh
python3 tools/three_x/manual.py check docs/mycelium.manual.json --check-evidence --root .
python3 tools/three_x/manual.py review docs/mycelium.manual.json --check-evidence --root .
python3 tools/three_x/manual.py build docs/mycelium.manual.json --output docs/manual.html
python3 tools/three_x/manual.py build docs/mycelium.manual.json --output docs/manual.html --check
python3 tools/check_docs.py
```

Record the date and inspected commit for substantive reviews. Review diagnostics surface inference,
evidence gaps, and stale reviews for human judgment. The vendored [CLI](../tools/three_x/manual.py) and
[schema](../tools/three_x/manual.schema.json) come from [3x revision 87e3791](https://github.com/aedmark/3x-documentation-scheme/tree/87e37914724fc35b1cf0388f45b061571691f46a)
under the [MIT license](../tools/three_x/LICENSE).

## Audiences and ownership

| Document | Primary audience | Owns | Does not own |
| --- | --- | --- | --- |
| `../README.md` | Users and newcomers | Purpose, quick start, public entry points | Internal workflow or session state |
| [Static homepage](index.html) | Users and newcomers | Interactive overview of core physics, fruiting bodies, firewall, and quickstart | Canonical architecture or decision logs |
| `../AGENTS.md` | Coding agents and maintainers | Standing working rules and repository conventions | Feature history or design rationale |
| `../ROADMAP.md` | Maintainers and contributors | Planned scope and status | Detailed implementation notes |
| [3x manual source](mycelium.manual.json) | Users and maintainers | Evidence-linked What, How, and Why overview | Canonical detailed records |
| [Site homepage](index.html) | Visitors and newcomers | A visual tour of the core, physics, fruiting bodies, and firewall | Canonical records or verification evidence |
| [INVARIANTS.md](INVARIANTS.md) | Maintainers | Stable IDs and sources for standing project constraints | New agent instructions |
| `HANDOFF.md` | The next work session | Current state, active context, immediate next steps | Permanent design rules |
| `ARCHITECTURE.md` | Developers | System shape, interfaces, invariants, data flow | Chronological history |
| [HONEST_MEMORY_PLAN.md](HONEST_MEMORY_PLAN.md) | Maintainers | How saved facts are tested, and the results (Phase 12) | How memory works in the app |
| [LICHEN_TURN_PLAN.md](LICHEN_TURN_PLAN.md) | Maintainers | Structured turn contract, play modes, rollout progress | Current state summary or verification commands |
| `archive/BONEAMANITA_TRANSITION.md` | Maintainers continuing the successor | BoneAmanita observations, verified results, and transfer lessons | Mycelium implementation status |
| [Foundation review](archive/FOUNDATION_REVIEW.md) | Maintainers | Hypervisor and Vedas transfer findings at the inspected revisions | Live work status |
| [Blind conversation panel](archive/CONVERSATION_PANEL.md) | Reviewers | Matched live replies for the P4-04 human read | Call trace or human verdicts |
| [Conversation comparison results](archive/CONVERSATION_RESULTS.md) | Maintainers | Human preferences, call timings, and draft attribution for P4-04 | General claims about model quality |
| [Single-pass prompt trial](archive/SINGLE_PASS_PANEL.md) | Reviewers | Matched live replies for the P4-07 human read | Prompt identities or model timings |
| [Single-pass prompt results](archive/SINGLE_PASS_RESULTS.md) | Maintainers | Prompt variant, human judgments, and measured behavior | General claims about model quality |
| [Blind model comparison](archive/MODEL_TRIAL_PANEL.md) | Reviewers | Matched live replies for the P4-08 model read | Model identities or final model choice |
| [Model trial results](archive/MODEL_TRIAL_RESULTS.md) | Maintainers | Blind preferences and conditions for the Core Chat model recommendation | General claims about model quality |
| [Recall trial results](archive/RECALL_RESULTS.md) | Maintainers | Matched window-only and window-plus-recall replies, and the conditions for the memory decision | General claims about model quality |
| `DECISIONS.md` | Future decision-makers | Rationale and alternatives for durable choices | Routine implementation detail |
| `TESTING.md` | Contributors and release owners | Verification commands, coverage boundaries, known pitfalls | A duplicate of current test results |
| [Live Trial Guide](LIVE_TRIAL_GUIDE.md) | Users and reviewers | Step-by-step live Ollama walkthrough across the Hub, Core Chat, Lichen, Muscaria, Spore, and Diagnostics | Automated offline assertions |
| `SECURITY.md` | Users and developers | Sensitive assets, trust boundaries, reporting, secure defaults | Full operational incident history |
| `CHANGELOG.md` | Users | Released and unreleased user-visible changes | Commit-by-commit history |

## Update triggers

Update documents because a relevant fact changed, not merely because a session ended.

| Change | Required documentation |
| --- | --- |
| User-visible behaviour | README if onboarding changed; CHANGELOG |
| Component, interface, dependency, or data-flow change | ARCHITECTURE |
| Durable tradeoff or reversal | DECISIONS; mark the old decision superseded |
| Test command, coverage, fixture, or environment change | TESTING |
| Secret, trust boundary, sensitive data, or reporting-path change | SECURITY |
| Work pauses with context another session needs | HANDOFF |
| Contribution or release workflow change | AGENTS |
| New planned work | ROADMAP, with origin and acceptance evidence |
| Change to a documented manual subject | Update the 3x source and regenerate the manual |

## Optional documents

Create these only when the project needs them, and add them to the tables above:

- `docs/api/` for stable public interfaces, preferably generated from executable schemas where practical.
- `docs/runbooks/` for repeatable operational procedures, each with prerequisites, rollback, and verification.
- `docs/data/` for schemas, retention, migrations, and compatibility guarantees.
- `docs/incidents/` for sanitized incident reviews and follow-up actions.
- `docs/GLOSSARY.md` when domain vocabulary outgrows the table in `AGENTS.md`.
- `SUPPORT.md`, `CODE_OF_CONDUCT.md`, or licensing/contributor policy for public projects.

## Style and evidence

- Lead with the reader's task or the current truth.
- Use exact commands and repository-relative paths; avoid screenshots for procedures when text will remain searchable.
- Label examples as examples. Do not make sample credentials, hosts, or IDs look real.
- Date volatile observations and identify the environment or commit when it affects reproducibility.
- Tag handoff evidence as `[OBSERVED]`, `[DEDUCED]`, `[CONTRACT]`, `[HYPOTHESIS]`, or `[UNTESTED]`. Use roadmap IDs for live next steps.
- Trace the originating decision, rule, or commit before changing a guard. Surface a conflicting premise or incomplete evidence before building on it.
- Link to the source of truth instead of restating it. If duplication is necessary, identify which copy is canonical.
- Keep secrets, personal information, private URLs, and raw production data out of documentation and fixtures.
