"""Prints a clear trace of every tool call.

These logs are the whole point of the learning project: you read them to see
exactly what the agent did — the tool name, the arguments it chose, and the
raw result that came back — *before* any friendly summary reaches the user.
"""

import json


def log_tool_call(name, arguments, result):
    """Print a bordered block describing one tool call and its raw result."""
    border = "=" * 60
    print(border)
    print(f"TOOL CALL: {name}")
    print(f"ARGUMENTS: {json.dumps(arguments)}")
    print("RAW RESULT:")
    print(json.dumps(result, indent=2))
    print(border)
