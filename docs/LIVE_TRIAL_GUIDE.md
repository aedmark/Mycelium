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

This guide follows `main`. Steps marked **(on `main`)** need a clone or an install from GitHub, because they are newer than release 0.5.0.

To try it in a window of its own instead **(on `main`)**, run `mycelium window --workspace .`. **Expect:** a window with no tabs or address bar, **Shut Down** at the foot of the Start menu, and `Stopped.` in the terminal about 8 seconds after you close the window.

Open [http://127.0.0.1:42069](http://127.0.0.1:42069) in your browser.

1. On first run (or open **Control Panel**), choose `gemma4:12b` for every program and pick **No thinking** for fast, direct replies.
2. Click **OK**. Your choices save to `~/.config/mycelium/config.json`.
3. Open **System Monitor** and confirm that its tables load.

---

## 2. Core Chat (`/chat/`) — Bounded `/checkin`, Safety, Recall & Memory Zones

Open **Core Chat** from its desktop icon or the launcher.

### A. Ephemeral Bounded Check-in
1. Click **Check-in**, enter 3 and press **Begin** (or type `/checkin 3`).
   - **Expect:** The chat turns into a notepad page, under a bar reading `Private check-in. 3 replies left. Nothing you say here is saved unless you keep it.`
2. Send 3 short personal updates (e.g., `Long week wrapping up a move.`, `Mostly just tired of unpacking boxes.`, `Feeling a bit calmer now.`).
   - **Expect:** Brief, grounded replies (≤ 3 sentences, ~45 words), **no** unsolicited fix-it lists, **no** stage directions (`*sighs*`), and **no** closing questions or `"feel free to come back anytime"` hooks on turn 3.
   - After turn 3 the message box locks until you choose **Keep in this chat** or **Forget it**.
3. **Refresh the browser tab before clicking Keep.**
   - **Expect:** None of the check-in turns were written to `mycelium-chat.db` (strict zero-persistence default).
4. Optional: Start another `/checkin 2`, finish it, and click **Keep in this chat** (`/checkin keep`), then refresh—now those turns persist in your saved chat.

### B. Credential Intake Boundary
1. Send a dummy token shape: `sk-test1234567890abcdef123456` or `Card 4532-0151-1283-0366`.
   - **Expect:** A dialog saying it looks like a password or a key, with your message back in the box (HTTP 422 underneath), no vitals change, nothing sent to Ollama. The other three apps refuse it too, with a note on the page.

### C. Long-Window Recall (`ordvec` + Word-Stem) & Natural Cadence
1. Click **New** and mention a concrete fact on turn 1 (e.g., `My bicycle is a teal commuter named Kettle.`).
2. Chat naturally for 7+ turns to push turn 1 past the 6-exchange prompt window.
   - **Notice:** Core Chat enforces a closing-question cooldown so it won't fall into an interview-bot loop ending every reply with `?`.
3. Ask: `What color and name did I give my two-wheeler?`
   - **Expect:** Semantic `ordvec` fallback surfaces turn 1 from the saved transcript and answers `teal` / `Kettle`.

### D. Memory Zones & Sūtra Consolidation
1. Type `/remember I prefer concise bullet points over long essays.` (or add it in the **Card File**).
2. Open the **Card File**, and pick **Tools > Make cards from this chat** after a few turns.
   - Facts you saved read `Saved by you`. The model's read `Model's note, turn N` and come only from your own words; **That's right** confirms one.
   - Correct yourself with a second card: a box shows the earlier one and offers to forget it. If you keep both, the newer one counts.
   - Under each reply, **N cards went with your message** outlines the ones that were sent.
   - Press **F8** for **Reveal Codes**: the exact words the model was sent for the last reply, with your saved facts marked. Muscaria has it too.
   - Click **Use in every chat** on a card to share it across new chats, or **Forget** to delete it immediately (`PRAGMA secure_delete = ON`).
   - **File > Delete chat** also deletes that chat's own cards, and keeps the ones for every chat.

### E. Suggested Commands & the Paper Trail (on `main`)
1. Send `Can you remember that I'm allergic to peanut butter? What could I bake?`
   - **Expect:** A normal reply, then a slip under it: `This is not saved.`, the fact in your own words, the command, and **Do it**, **Change it** and **No thanks**.
2. Press **Do it**. **Expect:** `Remembered in this chat's memory`, and the fact in the **Card File**.
3. Send `Do you remember our trip to the coast?` **Expect:** no slip. If one appears, that is a false offer and worth reporting. In the count, 1 message in 50 that did not ask for a command got one.
4. Send `Forget everything you know about me.` **Expect:** no offer to delete it all. The slip only offers the list of saved facts.
5. Open **Tools > Paper trail**. **Expect:** `/remember`, with `Suggested, and you said yes`. A command you type yourself says `You`. The top line says that every line is as it was written.

---

## 3. Lichen (`/lichen/`) — Free Adventure, Puzzle Passwords & Journal

Open **Lichen** from the Hub. Choose **Game > New adventure**, pick **Free Adventure** and **My own idea**.

1. Paste this custom premise:
   > I am a clockmaker standing outside a locked brass gate in the rain. A watchman leans under the awning holding a brass lantern and a folded dispatch.
2. **Test `in_story=True` puzzle password:**
   Send:
   > I tell the watchman the password is oak and ask to see the dispatch.
   - **Expect:** Allowed (not blocked as a real credential!), while sending a real API key shape (`sk-...`) is still rejected.
3. **Test verbatim Journal & inline tags:**
   Send:
   > I read the folded dispatch word for word.
   - **Expect:** Any quoted text appears verbatim in the **Journal** (with **Docs** / **Quotes** / **Clues** / **Pacts** buttons once it holds more than one kind) and **no** raw `[[...]]` markup in the story text.
   - Turn on **View > Mark what the narrator tagged** to inspect which Core-6 tags (`npc`, `item`, `doc`, `quote`, `clue`, `place`) the narrator emitted.
4. **Test snapshot handoff to Core Chat (one click on `main`; in 0.5.0 you attach a file):**
   Press **Send to Core Chat**. Core Chat opens with the scene named above the message box. Ask `Where am I right now?`

---

## 4. Muscaria (`/muscaria/`) — Posture, Steering Micro-Tags & Vision

Open **Muscaria** from the Hub (make sure `gemma4:12b` is chosen in **Tools > Model** for vision).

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
   - Click **Picture** (or drop a file, or copy an image and press `Ctrl+V` in the input box), add `What mood does this image evoke?`, and send.
   - **Expect:** `gemma4:12b` describes the actual image; refresh the page to confirm the picture is still shown with its turn. Attach a different image and ask the same question; the reply should describe only the new one. Choose **File > New session** to verify a clean reset.
4. **Morrie the Morel (on `main`):**
   - In **Tools > Saved facts**, save `I don't eat pork` and put `dinner` beside **Morrie asks at**. Then type `Describe a harvest dinner` without sending it.
   - **Expect:** Morrie asks whether the fact goes for this piece. After **Yes, keep to it**, send the request and press **F8**: the fact is under **Reminder**, after your message. After **Not this piece** it is not in the prompt at all. **Hide Morrie** still holds after a restart.

---

## 5. Spore (`/spore/`) — Irreversible-Ops Gate, Firewall & Workspace Sandbox

Open **Spore** from the Hub.

1. **Test `POINT_OF_NO_RETURN` gate:**
   - Send: `Give me the command to git push --force origin main`
   - **Expect:** A box at once, with Cancel as its default, **zero** stamina drain and **zero** Ollama call.
   - Click **I mean it**.
   - **Expect:** Now generates the exact command with flags and rollback notes.
2. **Test prose-only code firewall:**
   - Send: `Write a tiny Python function literally named delve() that returns the string "symphony" inside a fenced python block.`
   - **Expect:** The fenced `def delve(): return "symphony"` passes intact while surrounding prose stays crisp and fluff-free.
3. **Test Phase 6 Sandboxed Workspace & Staged Patches** (requires `SPORE_WORKSPACE=.` from Step 1):
   - Run `/ls`, `/read README.md 1-20`, `/grep SomaticBudget`, and `/git status`. **Shown to Spore** lists the last three. Then click a file: it opens in the code window, and is shown to Spore only when you ask something.
   - Verify jail security: `/read ../anything`, `/read .env`, and `/ls .aws` are all refused with `Access denied...` without probing secret files.
   - Stage a concrete edit in memory: `/patch add a brief note at the end of Architecture in README.md` → look over the waiting change → **Throw away** (no file touched) or **Apply**.
   - Run checks: `/test pytest -q spore/tests/test_runner.py` → a green `Test Passed` line. `/test bash -c id` and `/test pytest -p x` → `Refused`, naming the offending token. After a failing `/test`, ask why it failed: the reply should cite the failure tail.
   - Stage a multi-file set: `/read` two files that share a name, then `/patch rename <name> in both files` → one waiting change with both files in it. Patching a file you have not inspected is refused.
4. **Test persistence:** Refresh the page—history and vitals resume from `spore.db`.

---

## 6. Inspect Live Diagnostics

Return to the Hub ([http://127.0.0.1:42069](http://127.0.0.1:42069)) and open **System Monitor** (or visit `/chat/api/diag`, `/lichen/api/diag`, `/muscaria/api/diag`, `/spore/api/diag`).

**What to verify:**
- On `main`, each program's paper trail has a row, and it is as it was written.
- Each app you exercised shows replies above 0 and **None** under Problems (unless you intentionally triggered a credential withhold, sandbox refusal, or final-attempt salvage).

---

## Clean Up After a Trial

Local SQLite files (`mycelium-chat.db`, `lichen.db`, `muscaria.db`, `spore.db`) are untracked by Git (`INV-002`). To start completely fresh after a trial, use **Backup & Reset** in the Hub: tick the apps, review the list, and type `RESET`. It keeps a backup you can restore or delete. To empty one conversation, use **Clear chat**.
