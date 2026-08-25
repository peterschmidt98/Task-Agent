# Telegram Task Agent

A small, deliberately readable learning project: a Telegram bot that manages a
task board in Airtable using Claude for natural-language tool-calling.

You talk to the bot in plain language ("add a task to write the grant report",
"move the accountant task to doing", "what's outstanding?"). Claude decides
which tool to call; the code runs the tools against Airtable and logs every
step so you can read the trace.

## What it does

- **Reads** the board live on every request (never caches — so manual card
  moves you make by dragging in Airtable are always reflected).
- **Creates** and **moves** tasks — but only after you confirm.
- **Logs** every tool call (name, arguments, raw result) to the console before
  any friendly summary. Reading these logs is the point of the project.

### The board

One Airtable table (`Tasks`) with three fields:

| Field    | Type          | Values                    |
| -------- | ------------- | ------------------------- |
| `title`  | text          | free text                 |
| `label`  | single select | `ngo`, `project`          |
| `status` | single select | `to_do`, `doing`, `done`  |

### The three tools

- `list_tasks(label?, status?)` — read-only, no confirmation.
- `create_task(title, label)` — new tasks always start at `to_do`.
- `move_task(task_id, new_status)` — changes status only.

### The confirmation guardrail

`create_task` and `move_task` never run straight away. When Claude asks to call
one, the code **pauses**, describes what it's about to do, and waits for you to
reply `yes` or `no`. This yes/no is matched deterministically in plain code
(`confirmation.py`) — it is *not* routed back through Claude — so the guardrail
cannot be talked around. `list_tasks` is read-only and runs freely.

## Files

| File                | Role                                                        |
| ------------------- | ----------------------------------------------------------- |
| `config.py`         | Loads env vars; fails loudly if any required one is missing |
| `airtable_tools.py` | The three tools + their JSON schemas for Claude             |
| `logging_utils.py`  | Prints the bordered tool-call trace                         |
| `confirmation.py`   | Deterministic yes/no matcher for the guardrail              |
| `agent.py`          | The Claude tool-calling loop + confirm-before-write gating  |
| `bot.py`            | Telegram long-polling front end + per-chat session state    |

## Setup

1. **Create a virtual environment and install dependencies:**

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. **Configure secrets:** copy `.env.example` to `.env` and fill in:

   - `TELEGRAM_BOT_TOKEN` — from [@BotFather](https://t.me/BotFather)
   - `ANTHROPIC_API_KEY` — from the Anthropic console
   - `AIRTABLE_API_KEY` and `AIRTABLE_BASE_ID` — from Airtable
   - `AIRTABLE_TABLE_NAME` — defaults to `Tasks`

   `.env` is gitignored, so your secrets never get committed.

3. **Run the bot:**

   ```powershell
   python bot.py
   ```

   Then message your bot on Telegram. Watch the console — every tool call
   prints a trace block.

## Reading the traces: three things to check

The whole point is to learn to read agent traces. After you run it, send these
three messages and read the console logs to confirm the behavior:

1. **Does `create_task` really wait for confirmation?**
   Send: *"add a task to write the grant report for the ngo"*
   → The bot should describe the new task and ask you to confirm. Nothing
   should be written to Airtable until you reply `yes`. In the logs, the
   `TOOL CALL: create_task` block should appear **only after** you confirm.

2. **Does `move_task` do a `list_tasks` first?**
   Send: *"move the grant report task to doing"*
   → In the logs you should see a `TOOL CALL: list_tasks` block (Claude
   resolving the title to a `task_id`) **before** it proposes the move. Then it
   should ask for confirmation before the `move_task` block appears.

3. **Does an ambiguous task trigger a clarifying question, not a silent guess?**
   Create two tasks that both mention "accountant", then send:
   *"move the accountant task to done"*
   → Claude should notice more than one match and **ask you which one** rather
   than picking one. You should see a `list_tasks` call in the logs, followed
   by a question back to you — not a `move_task` call.

Bring the traces back to read together.

## Notes

- Uses `claude-opus-4-7` with a manual tool-calling loop (so the human-in-the-
  loop confirmation gate can be inserted). One tool call per turn
  (`disable_parallel_tool_use`) keeps traces clean.
- Session state is in-memory per chat; restarting the bot forgets pending
  actions and conversation history.
- Telegram uses long-polling (`getUpdates`), not webhooks — no public URL
  needed.
