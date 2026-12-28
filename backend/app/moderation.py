"""Rule-based message moderation: fast, offline, explainable (no API call on the hot path)."""
import re

_ABUSE = re.compile(r"\b(fuck\w*|shit\w*|bitch\w*|asshole|bastard|idiot|stupid|moron|dumbass|retard\w*|kill yourself|kys)\b", re.I)
_LINK = re.compile(r"(https?://|www\.)\S+", re.I)
_CONTACT = re.compile(r"(\b\d{10}\b|\+\d[\d\s-]{9,}|\b[\w.]+@[\w.]+\.\w+\b)")


def check(text):
    """Return (verdict, reason). verdict: 'ok' | 'block'."""
    if _ABUSE.search(text):
        return "block", "Please keep the conversation respectful."
    if len(_LINK.findall(text)) > 2:
        return "block", "Too many links – this looks like spam."
    if re.search(r"(.)\1{14,}", text):
        return "block", "Message looks like spam."
    return "ok", ""


def sharing_personal_contact(text):
    """Soft signal (not blocked): shown to the sender as a safety tip."""
    return bool(_CONTACT.search(text))
