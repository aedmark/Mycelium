# 🍄 Mycelium Network

An office suite for the language models on your own computer, dressed as Windows 98: a chat, a picture adventure, a word processor and a code workshop,
on one desktop. With a model that runs on your computer, nothing you write leaves it. Under it is a biological core, grown from the BoneAmanita monolith, that gives each program stamina and moods and lets them shape its replies.

- **New here?** Follow the step-by-step [Live Trial Guide](docs/LIVE_TRIAL_GUIDE.md) to try every mode in ~15 minutes.
- **Want the architecture & rationale?** Open the [3x project manual](docs/manual.html) or the [documentation map](docs/README.md).

## Architecture
- **Mycelium (Core Chat · `/chat/`):** The shared biological core library, and the Works 98 pages every program is built on—semantic physics with homeostasis, `SomaticBudget` & `PartnerState`, Lexical Firewall with 0 ms inline repairs and soft-crime salvage, `StageArbiter`, private bounded `/checkin`, 3-tier Memory Zones (`/remember`, `/consolidate`), `ordvec` semantic recall, credential intake screening and a tamper-evident paper trail (in all four apps), `ReceiptLedger` (`/api/diag`), Substrate Doctor, and Halcyon SQLite persistence.
- **Lichen (Adventure · `/lichen/`):** Text Adventure & Free Adventure with drawn scenes you can click, Cartographer mapping, single-custody containers, deterministic verbatim **Journal**, hidden Core-6 inline narrator tags, story-safe puzzle passwords (`in_story=True`), two-pass continuity + `/review`, and shared Stamina/Cortisol/Dopamine pacing.
- **Muscaria (Creative · `/muscaria/`):** Exploratory vs. directive creative posture, inline steering micro-tags (`[!r]`, `[!k]`, `[!l]`, `[!s]`), multi-modal image prompts (pick, drop or paste up to 4 images), soft-crime salvage, and Halcyon persistence.
- **Spore (Technical Kernel · `/spore/`):** Strict technical & code generation with prose-only code firewall, code-fence-safe low-ATP trimming, `POINT_OF_NO_RETURN` `/confirm` gate for irreversible commands, and opt-in jailed local workspace tooling (`SPORE_WORKSPACE`: `/ls`, `/read`, `/grep`, `/git status`, `/git diff`, `/test`, multi-file `/patch` → `/confirm` with all-or-nothing auto-rollback).

## Quick Start

Requires **Python 3.10+** and a local **[Ollama](https://ollama.com/)** instance listening on port `11434`.

### Install globally without cloning (recommended on Linux/Arch/macOS)

```sh
# Mycelium ships no chat model: pull any you like (Core Chat's prompt was tested with gemma4:12b),
# then pick it as the default when the Hub first opens. Embeddings are optional, for semantic recall.
ollama pull gemma4:12b
ollama pull nomic-embed-text

# Install isolated with uv (or pipx) — avoids PEP 668 system-Python conflicts
uv tool install mycelium-network
mycelium doctor
mycelium
```

This installs the latest release, 0.5.0. Parts of this page marked **(on `main`)** are newer than that. To have them now, install from GitHub:

```sh
uv tool install --force "git+https://github.com/aedmark/Mycelium.git"
```

The [changelog](docs/CHANGELOG.md) lists what each release holds, with the newest work under Unreleased.

### Or run from a local git clone (development)

```sh
# 1. Create and activate a virtual environment, then install editable package + CLI
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

# 2. Verify your local setup (Python, packages, SQLite, Ollama, models, embeddings)
mycelium doctor

# 3. Boot the Unified Hub (all 4 apps under one local server; add --workspace . for Spore sandbox)
mycelium --workspace .
```

*(You can also install with `pip install -r requirements.txt` and run `uvicorn hub:app --host 127.0.0.1 --port 42069` directly, or launch any single mode via `mycelium core`, `mycelium lichen`, `mycelium muscaria`, or `mycelium spore`.)*

**In a window of its own (on `main`):** `mycelium window` starts Mycelium and opens it without tabs or an address bar, and closing the window stops it. On Linux, `mycelium shortcut` puts it in your app menu (add the same options you would give `mycelium`, such as `--workspace PATH`; `--remove` takes it out). It needs Chrome, Chromium, Brave, Edge or Vivaldi as your default browser; with any other, or on a Mac, you get an ordinary browser window. The model server is never started or stopped for you.

Open [http://127.0.0.1:42069](http://127.0.0.1:42069). On first launch, the Hub checks Ollama, asks for a default model from the ones you have installed (or one for each app, and whether it thinks before replying), and saves your choices to `~/.config/mycelium/config.json`. Programs open from the desktop icons, the Start menu or **What would you like to do?**, and several can be open at once. You can switch models live in any app (click the model's name in the status bar, or **Tools > Model**), override via env vars (`MYCELIUM_MODEL`, `LICHEN_MODEL`, `MUSCARIA_MODEL`, `SPORE_MODEL`), or change them later in the Hub's **Control Panel**. **System Monitor** shows whether everything is healthy.

### Using a llama.cpp server (OpenAI-compatible)

Mycelium can also use an OpenAI-compatible chat server, such as `llama-server` from llama.cpp. Set the backend to `openai` in `~/.config/mycelium/config.json` (or with `MYCELIUM_LLM_BACKEND=openai`):

```json
{
  "llm_backend": "openai",
  "ollama_host": "http://127.0.0.1:8080",
  "embed_host": "",
  "models": {
    "core":     {"model": "qwen4", "think": false},
    "lichen":   {"model": "qwen4", "think": false},
    "muscaria": {"model": "qwen4", "think": false},
    "spore":    {"model": "qwen4", "think": false}
  }
}
```

- `ollama_host` is the chat server root. Mycelium calls `/v1/models` and `/v1/chat/completions`.
- `think: false` sends `chat_template_kwargs: {"enable_thinking": false}` and turns reasoning off on Qwen models.
- Embeddings stay on Ollama. Set `embed_host` or `MYCELIUM_EMBED_HOST` to change it (default `http://127.0.0.1:11434`).
- Set `llm_backend` back to `ollama` (or unset `MYCELIUM_LLM_BACKEND`) to return to Ollama.

You can also run any single app standalone:
- Core Chat: `uvicorn mycelium.api:app --host 127.0.0.1 --port 42069`
- Lichen: `uvicorn lichen.api:app --host 127.0.0.1 --port 42069`
- Muscaria: `uvicorn muscaria.api:app --host 127.0.0.1 --port 42069`
- Spore: `uvicorn spore.api:app --host 127.0.0.1 --port 42069`

## Mode Highlights

- **Core Chat (`/chat/`):** Conversations save locally in `mycelium-chat.db` and resume across refresh or restart; **New** keeps older threads in **Saved chats**. Click **Check-in** (or `/checkin [2-12]`) for a short, private talk on a notepad page. It stays out of SQLite unless you click **Keep in this chat** (`/checkin keep`), and **End and forget** (`/checkin forget`) drops it at once. The **Card File** (or `/remember`, `/remember --global`, `/consolidate`, `/forget`) holds your saved facts: add one, confirm or forget a note the model took, and use a card in this chat or every chat. Each reply names the cards that were sent with your message, and **Reveal Codes** (F8, also in Muscaria) shows the exact words the model was sent. **Suggested commands (on `main`, still being tested):** ask in plain words, as in "Can you remember that I'm allergic to peanut butter?", and a slip under the reply says what is saved now and offers the command that would do it. Nothing runs until you press **Do it**; **Tools > Suggest commands** turns the slips off.
- **Lichen (`/lichen/`):** Choose **Text Adventure** or **Free Adventure** in the browser. Both share Stamina, Cortisol, and Dopamine pacing and save locally in `lichen.db` (set `LICHEN_DB=other.db` for a separate campaign). Click what is in the picture, a place on the map or a thing in your pockets, or type: a click sends the same words. Both keep a **Journal** of what was quoted in the story, and Free Adventure can mark what its narrator tagged (**View** menu). Press **Send to Core Chat** in any mapped room to discuss your adventure with Core Chat (one click on `main`; in 0.5.0 the scene is a file you attach).
- **Muscaria (`/muscaria/`):** Persists exchanges and vitals in `muscaria.db` (**File > New session** starts over). Pick **Riff**, **Tighten**, **Darker** or **Sensory** for the next reply, or click one under the last reply to restyle it; typing `[!r]`, `[!k]`, `[!l]` or `[!s]` does the same (set `MUSCARIA_MOTIFS=off` to skip the two short calls that spot clichés before each reply; **Tools > The Muse's habits** or `/wells` shows the images your model keeps falling back into, and they get a wavy underline on the page: click one to **Avoid it next time** or say **It's fine here**). **Tools > Saved facts** shows what the Muse should know. On `main` you can also add facts there and give one its own words, and Morrie the Morel asks whether it goes for this piece when you type one (**Hide Morrie** sends him away for good). Click **Picture**, drop a file or press `Ctrl+V` to attach up to four PNG, JPEG, WebP, or GIF images on vision-capable models like `gemma4:12b`.
- **Spore (`/spore/`):** Persists history and vitals in `spore.db`. With a folder set (`mycelium --workspace PATH`), the page has its files, a code window and buttons for the commands below; the open file goes along with a question unless you untick it. Guards destructive operations (`git push --force`, `DROP TABLE`, `rm -rf`, `terraform destroy`, `deploy to prod`) behind `/confirm`. With `SPORE_WORKSPACE` set, inspects code strictly inside the jail (blocking traversal, symlink escapes, `.env*`, keys, `.db`, and credential dot-dirs), runs allowlisted checks with `/test [args]` (pytest, ruff, mypy, `node --test`, cargo, go; no shell, scrubbed environment, killed on timeout, redacted failure tail fed to the next turn), and stages surgical patch sets (up to 12 edits across 6 inspected files) in memory with `/patch` before applying them whole on `/confirm` (every file rolls back when `SPORE_VERIFY_CMD`, checked by the same policy, fails; `/restore` retries a rollback the disk refused). After a failed verification it stages one repaired patch for review, paid from ATP (`SPORE_REPAIR=0` turns this off), and `SPORE_PATCH_MODEL` can route patch proposals to their own model.

## Clearing and resetting

- **Clear chat** (Core Chat, Muscaria, Spore) empties the open conversation. Saved facts stay, and **Undo** works until your next message. In Lichen, **View > Clear the page** hides earlier lines and keeps the adventure.
- **File > New session** (Muscaria, Spore) also erases that app's saved facts, except global ones. It has no undo.
- **Backup & Reset** in the Hub is the factory reset. Tick the apps, review what will go, and type `RESET`. A checked backup is made first, in `mycelium-backups/` beside the databases, and can be restored from the same wizard. Backups still hold your old chats, so delete them there if you want those gone for good.

## Quick Command Reference

| App | Commands |
| --- | --- |
| **Core Chat** | `/checkin [2-12]`, `/checkin end`, `/checkin keep`, `/checkin forget`, `/remember [--global] <fact>`, `/memories`, `/forget <id\|all>`, `/consolidate` |
| **Lichen** | `look`, `inventory`, `take <item>`, `put <item> in <container>`, `set <item> down`, `/review` (Free Adventure), `/pause` |
| **Muscaria** | `[!r]` (riff), `[!k]` (tighten), `[!l]` (darker), `[!s]` (sensory), `/wells`, `/remember`, `/memories`, `/cue`, `/forget`, `/consolidate`, `/rest` |
| **Spore** | `/ls [path]`, `/read <path> [start-end]`, `/grep <pat> [path]`, `/git status`, `/git diff [path]`, `/context clear`, `/test [args]`, `/patch <desc>`, `/confirm`, `/cancel`, `/discard`, `/restore`, `/remember`, `/memories`, `/forget`, `/consolidate`, `/rest` |

## What it did, and what it only says it did

A model may say "I've noted that" when nothing was saved. On `main`, Core Chat and Spore take out most such claims and say what is true instead, but
[not all of them](docs/DECISIONS.md#d-032-the-model-points-the-code-decides-and-it-is-only-a-partial-fix-2026-12-31-accepted). Go by the paper trail:
**Tools > Paper trail** (on `main`) in each app lists every command you gave and how it ended. It lasts across restarts, no app can change it, and each app
tells you when something else has.

## Testing & Diagnostics

```sh
pytest                           # Offline deterministic tests (no Ollama required)
python -m mycelium.doctor        # Live substrate check against local Ollama
python3 tools/check_docs.py      # Repository documentation & link verification
```
