"""Telegram bot: long-polling front end for the task agent.

We use plain long-polling (getUpdates) with the requests library rather than a
framework, so the control flow is easy to read top to bottom.

Per-chat state lives in `sessions`:
    sessions[chat_id] = {
        "messages": [...],   # the running Claude conversation for this chat
        "pending": None or {tool_use_id, name, input},  # a write awaiting yes/no
    }
"""

import time

import requests

import config
from agent import resume_after_confirmation, run_loop
from confirmation import interpret_confirmation

API_URL = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}"

# chat_id -> session dict. In-memory only; restarting the bot forgets state.
sessions = {}


def _get_session(chat_id):
    """Return this chat's session, creating an empty one on first contact."""
    if chat_id not in sessions:
        sessions[chat_id] = {"messages": [], "pending": None}
    return sessions[chat_id]


def get_updates(offset):
    """Long-poll Telegram for new messages starting at `offset`."""
    response = requests.get(
        f"{API_URL}/getUpdates",
        params={"offset": offset, "timeout": 30},
        timeout=40,
    )
    response.raise_for_status()
    return response.json().get("result", [])


def send_message(chat_id, text):
    """Send a plain-text message to a chat."""
    requests.post(
        f"{API_URL}/sendMessage",
        json={"chat_id": chat_id, "text": text},
        timeout=20,
    )


def handle_message(chat_id, text):
    """Process one incoming user message and return the reply to send."""
    session = _get_session(chat_id)

    # If we're waiting on a yes/no for a write, that takes priority.
    if session["pending"] is not None:
        decision = interpret_confirmation(text)
        if decision is None:
            return "Please reply 'yes' to confirm or 'no' to cancel."

        pending = session["pending"]
        session["pending"] = None  # consume it either way
        reply, new_pending = resume_after_confirmation(
            session["messages"], pending, decision
        )
        session["pending"] = new_pending
        return reply

    # Otherwise this is a fresh request. Add it and run the agent loop.
    session["messages"].append({"role": "user", "content": text})
    reply, pending = run_loop(session["messages"])
    session["pending"] = pending
    return reply


def main():
    print("Bot started. Polling for messages... (Ctrl+C to stop)")
    offset = None
    while True:
        try:
            updates = get_updates(offset)
        except requests.RequestException as error:
            # Network hiccup — log and retry after a short pause.
            print(f"getUpdates failed: {error}")
            time.sleep(3)
            continue

        for update in updates:
            # Advance the offset so we don't re-receive this update.
            offset = update["update_id"] + 1

            message = update.get("message")
            if not message or "text" not in message:
                continue

            chat_id = message["chat"]["id"]
            text = message["text"]
            print(f"\nINCOMING [{chat_id}]: {text}")

            try:
                reply = handle_message(chat_id, text)
            except Exception as error:  # keep the bot alive on any error
                print(f"Error handling message: {error}")
                reply = f"Sorry, something went wrong: {error}"

            print(f"OUTGOING [{chat_id}]: {reply}")
            send_message(chat_id, reply)


if __name__ == "__main__":
    main()
