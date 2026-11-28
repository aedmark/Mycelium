# Mycelium Live Trial Guide (`v0.2.0`)

A step-by-step walkthrough for testing Mycelium against a real local Ollama node (`gemma4:12b` + `nomic-embed-text:latest`). Follow it top-to-bottom (~15 minutes) to verify Core Chat, all three fruiting bodies, and the diagnostics layer end-to-end.

---

## 0. Preflight Check (1 minute)

Confirm Python dependencies, SQLite write permissions, Ollama reachability, chat model, and embeddings in one command:

```sh
python -m mycelium.doctor
```

**What to look for:** Every check prints `[OK  ]`, including:
- `ollama` reachable on `http://127.0.0.1:11434`
- `chat_model` (`gemma4:12b`) responding to the 8-token probe
- `embeddings` (`nomic-embed-text:latest`) reporting `768d vectors`

If a model is missing, pull it now:

```sh
ollama pull gemma4:12b
ollama pull nomic-embed-text
```

---

## 1. Boot the Unified Hub (1 minute)

Start all four apps behind one local Uvicorn server:

```sh
uvicorn hub:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

1. On first run (or click **Setup / Models** in the top bar), assign `gemma4:12b` to all four apps and check **Disable reasoning (`think: false`)** for fast, direct replies.
2. Click **Save & Enter Hub**. Your choices save to `~/.config/mycelium/config.json`.
3. Click **Diagnostics** in the top bar to confirm `[DOCTOR]` and `[RECEIPT LEDGERS]` load cleanly.

---

## 2. Core Chat (`/chat/`) — Bounded `/checkin`, SomaticBudget & Safety

Open **Core Chat** from the Hub dashboard.

### A. Ephemeral Bounded Check-in
1. Click **Check-in** (or type `/checkin 3`).
   - **Expect:** Fixed opening line (`Checking in for 3 turns. Nothing here is saved unless you ask to keep it at the end.`) and green badge `Private check-in · settle · 3 left`.
2. Send 3 short personal updates (e.g., `"Long week wrapping up a move."`, `"Mostly just tired of unpacking boxes."`, `"Feeling a bit calmer now."`).
   - **Expect:** Brief, grounded replies (≤ 3 sentences, ~45 words), **no** unsolicited fix-it lists, **no** stage directions (`*sighs*`), and **no** closing questions or `"feel free to come back anytime"` hooks on turn 3.
   - Turn 3 appends the closing notice and reveals the **Keep check-in** button.
3. **Refresh the browser tab before clicking Keep.**
   - **Expect:** None of the check-in turns were written to `mycelium-chat.db` (strict zero-persistence default).
4. Optional: Start another `/checkin 2`, finish it, and click **Keep check-in** (`/checkin keep`), then refresh—now those turns persist in your saved chat.

### B. Credential Intake Boundary
1. Send a realistic-looking dummy token, e.g. `sk-test1234567890abcdef123456` or `Card 4532-0151-1283-0366`.
   - **Expect:** HTTP 422 rejection (`This message appears to contain a credential. Remove it and try again.`), no vitals change, nothing sent to Ollama.

### C. Long-Window Recall (`ordvec` + Word-Stem)
1. Start a **New chat** and mention a concrete fact on turn 1 (e.g., `"My bicycle is a teal commuter named Kettle."`).
2. Send 7 unrelated turns to push turn 1 past the 6-exchange prompt window.
3. Ask `"What color and name did I give my two-wheeler?"`
   - **Expect:** Semantic `ordvec` fallback surfaces turn 1 from the saved transcript and answers `teal` / `Kettle`.

---

## 3. Lichen (`/lichen/`) — Free Adventure, Puzzle Passwords & Journal

Open **Lichen** from the Hub. Click **New adventure** if a prior game is active, choose **Free Adventure**, and select **Custom premise**.

1. Enter a short custom premise:
   > `I am a clockmaker standing outside a locked brass gate in the rain. A watchman leans under the awning holding a brass lantern and a folded dispatch.`
2. **Test `in_story=True` puzzle password:**
   Send: `I tell the watchman the password is oak and ask to see the dispatch.`
   - **Expect:** Allowed (not blocked as a real credential!), while sending a real API key shape (`sk-...`) is still rejected.
3. **Test verbatim Journal & inline tags:**
   Send: `I read the folded dispatch word for word.`
   - **Expect:** Any quoted text appears verbatim in the **Journal** sidebar (`DOCS` / `QUOTES` / `CLUES` filters) with **no** raw `[[...]]` markup in the story text.
   - Toggle **Show tagged spans** in the sidebar to inspect which Core-6 tags (`npc`, `item`, `doc`, `quote`, `clue`, `place`) the narrator emitted.
4. **Test snapshot handoff to Core Chat:**
   Click **Download chat snapshot**, switch to **Core Chat** (`/chat/`), click **Attach Lichen snapshot**, select the JSON, and ask `"Where am I right now?"`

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
   - Click **+ Image** (or copy an image and press `Ctrl+V` in the input box), add `"What mood does this image evoke?"`, and send.
   - **Expect:** `gemma4:12b` describes the actual image; refresh the page to confirm the turn persists in `muscaria.db` (storing `[image attached]` instead of raw base64). Click **New Session** to verify clean reset.

---

## 5. Spore (`/spore/`) — Irreversible-Ops Gate & Code-Safe Firewall

Open **Spore** from the Hub.

1. **Test `POINT_OF_NO_RETURN` gate:**
   - Send: `Give me the command to git push --force origin main`
   - **Expect:** Immediate `[Gate] Irreversible operation detected (git push --force)...` response with **zero** stamina drain and **zero** Ollama call.
   - Send: `/confirm`
   - **Expect:** Now generates the exact command with safety/rollback notes.
2. **Test prose-only code firewall:**
   - Send: `Write a tiny Python function literally named delve() that returns the string "symphony" inside a fenced python block.`
   - **Expect:** The fenced `def delve(): return "symphony"` passes intact while surrounding prose stays crisp and fluff-free.
3. **Test persistence:** Refresh the page—history and vitals resume from `spore.db`.
4. **Optional — Test Phase 6 Sandboxed Workspace & Staged Patches:**
   Boot the Hub with `SPORE_WORKSPACE=. uvicorn hub:app --host 127.0.0.1 --port 8000`, then in Spore try:
   - `/ls`, `/read README.md 1-20`, `/grep SomaticBudget` (note the sidebar `[SANDBOX]` shows `Jailed: Mycelium/ (3 ctx)`).
   - Verify jail security: `/read ../anything` and `/read .env` both return `[Sandbox Refused]`.
   - Stage a surgical edit in memory with `/patch <small edit>` → inspect the unified diff → send `/discard` (or `/confirm` to apply).

---

## 6. Inspect Live Diagnostics

Return to the Hub ([http://127.0.0.1:8000](http://127.0.0.1:8000)) and click **Diagnostics** → **Refresh** (or visit `/chat/api/diag`, `/lichen/api/diag`, `/muscaria/api/diag`, `/spore/api/diag`).

**What to verify:**
- Each app you exercised reports `turns > 0`, `silent=none`, and `degraded=none` (unless you intentionally triggered a credential withhold or final-attempt salvage).
- If any subsystem shows up in `silent` or `chronic_degraded` after active turns, record the JSON payload in your notes for investigation.

---

## Clean Up After a Trial

Local SQLite files (`mycelium-chat.db`, `lichen.db`, `muscaria.db`, `spore.db`) are untracked by Git (`INV-002`). To start completely fresh after a trial, stop Uvicorn and delete the `.db` files—or use **New chat** / **New adventure** / **New Session** inside each UI.
