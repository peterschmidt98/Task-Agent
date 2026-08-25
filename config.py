"""Loads configuration from environment variables (and a local .env file).

Every secret lives in the environment — nothing is hardcoded here. If a
required variable is missing we fail loudly at startup rather than halfway
through a conversation.
"""

import os

from dotenv import load_dotenv

# Read a local .env file into os.environ if one exists.
load_dotenv()


def _require(name):
    """Return an environment variable's value, or raise if it's missing."""
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(
            f"Missing required environment variable: {name}. "
            f"Copy .env.example to .env and fill it in."
        )
    return value


# Required — the app cannot run without these.
TELEGRAM_BOT_TOKEN = _require("TELEGRAM_BOT_TOKEN")
ANTHROPIC_API_KEY = _require("ANTHROPIC_API_KEY")
AIRTABLE_API_KEY = _require("AIRTABLE_API_KEY")
AIRTABLE_BASE_ID = _require("AIRTABLE_BASE_ID")

# Optional — defaults to the table name we set up in Airtable.
AIRTABLE_TABLE_NAME = os.environ.get("AIRTABLE_TABLE_NAME", "Tasks")
