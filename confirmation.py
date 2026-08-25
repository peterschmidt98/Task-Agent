"""Deterministic yes/no matching for the confirmation step.

We deliberately do NOT ask Claude whether the user confirmed. The guardrail —
"never write without an explicit yes" — is enforced here in plain code, so it
cannot be talked around by the model. This keeps the confirmation honest and
auditable.
"""

YES = {
    "yes", "y", "confirm", "ok", "okay", "yep", "yup", "sure",
    "do it", "go", "go ahead", "yeah",
}

NO = {
    "no", "n", "cancel", "stop", "nope", "don't", "dont", "nah",
}


def interpret_confirmation(text):
    """Classify a reply as approval, refusal, or neither.

    Returns:
        True  -> the user clearly approved
        False -> the user clearly refused
        None  -> ambiguous; caller should ask again
    """
    # Normalise: lowercase, strip surrounding whitespace and trailing
    # punctuation like "yes!" or "ok." so they still match.
    cleaned = text.strip().lower().strip(".!?,")

    if cleaned in YES:
        return True
    if cleaned in NO:
        return False
    return None
