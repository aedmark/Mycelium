# Mycelium Live Trial Guide

A step-by-step walkthrough for trying Mycelium against a real local Ollama node (`gemma4:12b` + `nomic-embed-text:latest`). Follow it top-to-bottom (~15 minutes) to experience Core Chat, all three fruiting bodies, Memory Zones, Spore's sandboxed workspace tooling, and live diagnostics.

---

## 0. Setup & Preflight Check (2 minutes)

If you just cloned the repository:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
ollama pull gemma4:12b
ollama pull nomic-embed-text
```

Confirm Python, packages, SQLite permissions, Ollama reachability, chat model, and embeddings in one command:

```sh
mycelium doctor
```

**What to look for:** Every check prints `[OK  ]`, including:
- `ollama` reachable on `http://127.0.0.1:11434`
- `chat_model` (`gemma4:12b`) responding to the 8-token probe
- `embeddings` (`nomic-embed-text:latest`) reporting `768d vectors`

---

## 1. Boot the Unified Hub (1 minute)

Start all four apps behind one local Uvicorn server (with Spore's read-only/staged workspace sandbox pointed at this repo):

```sh
mycelium --workspace .
```

*(Without editable install, run `SPORE_WORKSPACE=. uvicorn hub:app --host 127.0.0.1 --port 42069` with the env var **before** the binary.)*

Open [http://127.0.0.1:42069](http://127.0.0.1:42069) in your browser.

1. On first run (or click **Setup / Models** in the top bar), choose `gemma4:12b` as the default model and set **Reasoning** to **Off** for fast, direct replies.
2. Click **Save & Enter Hub**. Your choices save to `~/.config/mycelium/config.json`.
3. Click **Diagnostics** in the top bar to confirm `[DOCTOR]` and `[RECEIPT LEDGERS]` load cleanly.

---

## 2. Core Chat (`/chat/`) — Bounded `/checkin`, Safety, Recall & Memory Zones

Open **Core Chat** from the Hub dashboard.

### A. Ephemeral Bounded Check-in
1. Click **Check-in** (or type `/checkin 3`).
   - **Expect:** Fixed opening line (`Checking in for 3 turns. Nothing here is saved unless you ask to keep it at the end.`) and green badge `Private check-in · settle · 3 left`.
2. Send 3 short personal updates (e.g., `Long week wrapping up a move.`, `Mostly just tired of unpacking boxes.`, `Feeling a bit calmer now.`).
   - **Expect:** Brief, grounded replies (≤ 3 sentences, ~45 words), **no** unsolicited fix-it lists, **no** stage directions (`*sighs*`), and **no** closing questions or `"feel free to come back anytime"` hooks on turn 3.
   - Turn 3 appends the closing notice and reveals the **Keep check-in** button.
3. **Refresh the browser tab before clicking Keep.**
   - **Expect:** None of the check-in turns were written to `mycelium-chat.db` (strict zero-persistence default).
4. Optional: Start another `/checkin 2`, finish it, and click **Keep check-in** (`/checkin keep`), then refresh—now those turns persist in your saved chat.

### B. Credential Intake Boundary
1. Send a dummy token shape: `sk-test1234567890abcdef123456` or `Card 4532-0151-1283-0366`.
   - **Expect:** HTTP 422 rejection (`This message appears to contain a credential. Remove it and try again.`), no vitals change, nothing sent to Ollama.

### C. Long-Window Recall (`ordvec` + Word-Stem) & Natural Cadence
1. Click **New chat** and mention a concrete fact on turn 1 (e.g., `My bicycle is a teal commuter named Kettle.`).
2. Chat naturally for 7+ turns to push turn 1 past the 6-exchange prompt window.
   - **Notice:** Core Chat enforces a closing-question cooldown so it won't fall into an interview-bot loop ending every reply with `?`.
3. Ask: `What color and name did I give my two-wheeler?`
   - **Expect:** Semantic `ordvec` fallback surfaces turn 1 from the saved transcript and answers `teal` / `Kettle`.

### D. Memory Zones & Sūtra Consolidation
1. Type `/remember I prefer concise bullet points over long essays.` (or click **Memories** → **Consolidate** after a few turns).
2. Click **Memories** in the toolbar to inspect saved sūtras.
   - Facts you saved read `[saved]`. Notes from **Consolidate** read `[from chat, turn N]` and come only from your own words.
   - Correct yourself with a second `/remember`: both stay, the newer one counts, and the reply offers a `/forget` for the old one.
   - Click **Pin Global** on a memory to share it across new chats, or **Forget** to delete it immediately (`PRAGMA secure_delete = ON`).
   - Deleting a chat via **Delete** automatically purges all chat-scoped memories while keeping explicitly pinned global ones.

---

## 3. Lichen (`/lichen/`) — Free Adventure, Puzzle Passwords & Journal

Open **Lichen** from the Hub. Click **New adventure** if a prior game is active, choose **Free Adventure**, and select **Custom premise**.

1. Paste this custom premise:
   > I am a clockmaker standing outside a locked brass gate in the rain. A watchman leans under the awning holding a brass lantern and a folded dispatch.
2. **Test `in_story=True` puzzle password:**
   Send:
   > I tell the watchman the password is oak and ask to see the dispatch.
   - **Expect:** Allowed (not blocked as a real credential!), while sending a real API key shape (`sk-...`) is still rejected.
3. **Test verbatim Journal & inline tags:**
   Send:
   > I read the folded dispatch word for word.
   - **Expect:** Any quoted text appears verbatim in the **Journal** sidebar (`DOCS` / `QUOTES` / `CLUES` filters) with **no** raw `[[...]]` markup in the story text.
   - Toggle **Show tagged spans** in the sidebar to inspect which Core-6 tags (`npc`, `item`, `doc`, `quote`, `clue`, `place`) the narrator emitted.
4. **Test snapshot handoff to Core Chat:**
   Click **Download chat snapshot**, switch to **Core Chat** (`/chat/`), click **Attach Lichen snapshot**, select the JSON, and ask `Where am I right now?`

---

## 4. Muscaria (`/muscaria/`) — Posture, Steering Micro-Tags & Vision

Open **Muscaria** from the Hub (make sure `gemma4:12b` is selected in the Model dropdown for vision).

1. **Exploratory vs. Directive posture:**
   - Exploratory: `Ideas for a short story set inside an abandoned subway greenhouse` → expect 2–3 distinct, divergent directions.
   - Directive: `Write the opening paragraph in present tense, second person.` → expect the paragraph directly with no preamble or wrap-up.
2. **Steering micro-tags:**
   - Try `[!r] Push the greenhouse setting stranger.` (riff boldly)
   - Try `[!k] Tighten that opening to three sharp sentences.` (keep tight)
   - Try `[!l] Make the atmosphere darker and higher-contrast.` (darker/stranger)
   - Try `[!s] Slow down and ground it in smell and temperature.` (concrete sensory)
   - **Expect:** Tags are stripped from saved history and steer the prose cleanly.
3. **Multi-modal vision:**
   - Click **+ Image** (or copy an image and press `Ctrl+V` in the input box), add `What mood does this image evoke?`, and send.
   - **Expect:** `gemma4:12b` describes the actual image; refresh the page to confirm the picture is still shown with its turn. Attach a different image and ask the same question; the reply should describe only the new one. Click **New Session** to verify clean reset.

---

## 5. Spore (`/spore/`) — Irreversible-Ops Gate, Firewall & Workspace Sandbox

Open **Spore** from the Hub.

1. **Test `POINT_OF_NO_RETURN` gate:**
   - Send: `Give me the command to git push --force origin main`
   - **Expect:** Immediate `[Gate] Irreversible operation detected (git push --force)...` response with **zero** stamina drain and **zero** Ollama call.
   - Send: `/confirm`
   - **Expect:** Now generates the exact command with flags and rollback notes.
2. **Test prose-only code firewall:**
   - Send: `Write a tiny Python function literally named delve() that returns the string "symphony" inside a fenced python block.`
   - **Expect:** The fenced `def delve(): return "symphony"` passes intact while surrounding prose stays crisp and fluff-free.
3. **Test Phase 6 Sandboxed Workspace & Staged Patches** (requires `SPORE_WORKSPACE=.` from Step 1):
   - Run `/ls`, `/read README.md 1-20`, `/grep SomaticBudget`, and `/git status`. Watch the sidebar `[SANDBOX]` status update (`Jailed: Mycelium/ (3 ctx)`).
   - Verify jail security: `/read ../anything`, `/read .env`, and `/ls .aws` all return `[Sandbox Refused] Access denied...` without probing secret files.
   - Stage a concrete edit in memory: `/patch add a brief note at the end of Architecture in README.md` → inspect the unified diff → send `/discard` (no file touched) or `/confirm` to apply cleanly.
   - Run checks: `/test pytest -q spore/tests/test_runner.py` → `[Test Passed]` and a green `Last test` line in the sidebar. `/test bash -c id` and `/test pytest -p x` → `[Sandbox Refused]` naming the offending token. After a failing `/test`, ask why it failed: the reply should cite the failure tail.
   - Stage a multi-file set: `/read` two files that share a name, then `/patch rename <name> in both files` → one combined diff headed `[Patch Staged] 2 files (...)`. Patching a file you have not inspected is refused.
4. **Test persistence:** Refresh the page—history and vitals resume from `spore.db`.

---

## 6. Inspect Live Diagnostics

Return to the Hub ([http://127.0.0.1:42069](http://127.0.0.1:42069)) and click **Diagnostics** → **Refresh** (or visit `/chat/api/diag`, `/lichen/api/diag`, `/muscaria/api/diag`, `/spore/api/diag`).

**What to verify:**
- Each app you exercised reports `turns > 0`, `silent=none`, and `degraded=none` (unless you intentionally triggered a credential withhold, sandbox refusal, or final-attempt salvage).

---

## Clean Up After a Trial

Local SQLite files (`mycelium-chat.db`, `lichen.db`, `muscaria.db`, `spore.db`) are untracked by Git (`INV-002`). To start completely fresh after a trial, use **Reset** in the Hub: tick the apps, review the list, and type `RESET`. It keeps a backup you can restore or delete. To empty one conversation, use **Clear chat**.
