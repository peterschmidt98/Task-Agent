"""The three tools Claude can call, backed by Airtable.

There are exactly three tools:
  - list_tasks : read-only, always queries Airtable live (never cached)
  - create_task: creates a new task, always at status "to_do"
  - move_task  : changes a task's status only

create_task and move_task are "write" tools and are gated behind a
confirmation step (see agent.py). list_tasks is read-only and runs freely.
"""

from pyairtable import Api

import config

# One Airtable client / table handle for the whole app.
_api = Api(config.AIRTABLE_API_KEY)
_table = _api.table(config.AIRTABLE_BASE_ID, config.AIRTABLE_TABLE_NAME)


# --- Which tools change data? ------------------------------------------------
# Anything in this set must be confirmed by the user before it runs.
WRITE_TOOLS = {"create_task", "move_task"}


def is_write_tool(name):
    """True if calling this tool would change the board (needs confirmation)."""
    return name in WRITE_TOOLS


# --- Helpers -----------------------------------------------------------------
def _simplify(record):
    """Turn a raw Airtable record into a small, flat dict.

    Airtable returns records shaped like {"id": ..., "fields": {...}, ...}.
    We flatten that to just the pieces the model (and our logs) care about.
    """
    fields = record.get("fields", {})
    return {
        "id": record["id"],
        "title": fields.get("title"),
        "label": fields.get("label"),
        "status": fields.get("status"),
    }


# --- The three tools ---------------------------------------------------------
def list_tasks(label=None, status=None):
    """Return all tasks, optionally filtered by label and/or status.

    Always fetches live from Airtable so we reflect any manual card moves the
    user made by dragging in the Airtable UI. We never cache board state.
    """
    tasks = [_simplify(record) for record in _table.all()]

    if label is not None:
        tasks = [task for task in tasks if task["label"] == label]
    if status is not None:
        tasks = [task for task in tasks if task["status"] == status]

    return tasks


def create_task(title, label):
    """Create a new task. New tasks always start at status 'to_do'."""
    record = _table.create({"title": title, "label": label, "status": "to_do"})
    return _simplify(record)


def move_task(task_id, new_status):
    """Change an existing task's status. Nothing else about it changes."""
    record = _table.update(task_id, {"status": new_status})
    return _simplify(record)


def execute_tool(name, tool_input):
    """Dispatch a tool call by name to the matching function above."""
    if name == "list_tasks":
        return list_tasks(**tool_input)
    if name == "create_task":
        return create_task(**tool_input)
    if name == "move_task":
        return move_task(**tool_input)
    raise ValueError(f"Unknown tool: {name}")


# --- Tool schemas handed to Claude -------------------------------------------
# These describe each tool's name, purpose, and parameters to the model.
TOOLS = [
    {
        "name": "list_tasks",
        "description": (
            "List tasks from the board. Always returns the current, live state. "
            "Optionally filter by label and/or status. Call this (with no "
            "filters, or filtered) whenever you need to know what is on the "
            "board — for example to resolve a task description to its id before "
            "moving it."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "label": {
                    "type": "string",
                    "enum": ["ngo", "project"],
                    "description": "Only return tasks with this label.",
                },
                "status": {
                    "type": "string",
                    "enum": ["to_do", "doing", "done"],
                    "description": "Only return tasks with this status.",
                },
            },
            "required": [],
        },
    },
    {
        "name": "create_task",
        "description": (
            "Create a new task on the board. The new task always starts with "
            "status 'to_do'. Infer the label from the message content."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Short description of the task.",
                },
                "label": {
                    "type": "string",
                    "enum": ["ngo", "project"],
                    "description": "Which board the task belongs to.",
                },
            },
            "required": ["title", "label"],
        },
    },
    {
        "name": "move_task",
        "description": (
            "Change an existing task's status. First call list_tasks to find "
            "the task's id from its description. If more than one task could "
            "match, ask the user which one instead of guessing."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "task_id": {
                    "type": "string",
                    "description": "The Airtable record id of the task to move.",
                },
                "new_status": {
                    "type": "string",
                    "enum": ["to_do", "doing", "done"],
                    "description": "The status to move the task to.",
                },
            },
            "required": ["task_id", "new_status"],
        },
    },
]
