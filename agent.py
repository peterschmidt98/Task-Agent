"""The Claude tool-calling loop, with confirm-before-write enforced in code.

The important idea: read-only tools (list_tasks) run automatically inside the
loop. Write tools (create_task, move_task) are NOT run when the model asks for
them. Instead we pause, describe the action, and hand a "pending action" back
to the bot. Only after the user replies "yes" (checked deterministically in
confirmation.py) does resume_after_confirmation() actually execute the write.

We run the loop manually (rather than using the SDK tool runner) precisely so
we can insert this human-in-the-loop gate.
"""

import json

import anthropic

from airtable_tools import TOOLS, execute_tool, is_write_tool
from logging_utils import log_tool_call

MODEL = "claude-opus-4-7"

# The SDK reads ANTHROPIC_API_KEY from the environment automatically.
client = anthropic.Anthropic()

SYSTEM_PROMPT = """You are a task-management assistant. You help manage a \
board of tasks stored in Airtable, through a Telegram chat.

Each task has:
- title: a short description
- label: either "ngo" or "project" (which board it belongs to)
- status: one of "to_do", "doing", "done"

You have exactly three tools:
- list_tasks(label?, status?): read the current board. Always reflects the \
live state. Use it freely.
- create_task(title, label): add a new task. New tasks always start at "to_do".
- move_task(task_id, new_status): change an existing task's status.

Rules:
- "Outstanding", "what's left", "what's due", "what do I still need to do" all \
mean tasks whose status is "to_do" or "doing" (exclude "done").
- To move a task, first call list_tasks to find its task_id from the user's \
description. If more than one task could match the description, ask the user \
which one you mean — do not guess.
- Infer the label ("ngo" or "project") from the content of the message.
- Before creating or moving a task, describe in plain language what you are \
about to do, referring to tasks by their human-readable title (never by their \
internal id). The application will ask the user to confirm before anything is \
written. Do not claim the action is done until you receive the result.
- Only use one tool at a time.
"""


def collect_text(response):
    """Join all text blocks from a model response into a single string."""
    parts = [block.text for block in response.content if block.type == "text"]
    return "\n".join(part for part in parts if part).strip()


def describe_action(tool_use):
    """A short, human-readable description of a pending write action."""
    name = tool_use.name
    args = tool_use.input
    if name == "create_task":
        return (
            f"create a new task \"{args.get('title')}\" "
            f"on the {args.get('label')} board (status: to_do)"
        )
    if name == "move_task":
        return (
            f"move task {args.get('task_id')} to status "
            f"\"{args.get('new_status')}\""
        )
    return f"run {name} with {json.dumps(args)}"


def build_confirmation_prompt(model_text, tool_use):
    """Combine the model's own explanation with a clear yes/no ask."""
    lines = []
    if model_text:
        lines.append(model_text)
    lines.append(f"I'm about to {describe_action(tool_use)}.")
    lines.append("Reply 'yes' to confirm or 'no' to cancel.")
    return "\n\n".join(lines)


def run_loop(messages):
    """Drive the model until it produces a final answer or needs confirmation.

    Returns a (reply_text, pending) tuple:
      - pending is None  -> reply_text is the final answer to send the user.
      - pending is a dict -> reply_text asks the user to confirm a write; the
        bot should hold onto `pending` and call resume_after_confirmation().
    """
    while True:
        response = client.messages.create(
            model=MODEL,
            max_tokens=2000,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            # At most one tool call per turn — keeps the trace clean and makes
            # the confirmation gate simple (never more than one pending write).
            tool_choice={"type": "auto", "disable_parallel_tool_use": True},
            messages=messages,
        )

        # Record the assistant turn (text and/or tool_use blocks) verbatim.
        messages.append({"role": "assistant", "content": response.content})

        # No tool requested -> this is the final answer.
        if response.stop_reason != "tool_use":
            return collect_text(response), None

        tool_use = next(b for b in response.content if b.type == "tool_use")

        # Write tools pause here — we do NOT execute yet.
        if is_write_tool(tool_use.name):
            pending = {
                "tool_use_id": tool_use.id,
                "name": tool_use.name,
                "input": tool_use.input,
            }
            prompt = build_confirmation_prompt(collect_text(response), tool_use)
            return prompt, pending

        # Read-only tool -> run it now and feed the result back to the model.
        result = execute_tool(tool_use.name, tool_use.input)
        log_tool_call(tool_use.name, tool_use.input, result)
        messages.append({
            "role": "user",
            "content": [{
                "type": "tool_result",
                "tool_use_id": tool_use.id,
                "content": json.dumps(result),
            }],
        })


def resume_after_confirmation(messages, pending, approved):
    """Execute (or cancel) a pending write, then continue the loop.

    Called by the bot once the user has answered the confirmation question.
    """
    if approved:
        result = execute_tool(pending["name"], pending["input"])
    else:
        result = {
            "status": "cancelled",
            "reason": "User declined to confirm the action.",
        }

    log_tool_call(pending["name"], pending["input"], result)
    messages.append({
        "role": "user",
        "content": [{
            "type": "tool_result",
            "tool_use_id": pending["tool_use_id"],
            "content": json.dumps(result),
        }],
    })

    return run_loop(messages)
