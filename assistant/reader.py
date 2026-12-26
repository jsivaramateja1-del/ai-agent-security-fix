"""The reader for the Contact-sales form.

Everything in the form is written by a stranger. The reader is plain code with
no tools: it cannot send, book, discount or look anything up. It turns one form
message into a small fixed record and nothing else. The note is only searched
for product names from our own list; its words are never copied.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import crm

# A plain company name: one line of letters, digits and spaces, with a few harmless marks.
PLAIN_COMPANY = re.compile(r"[^\W_](?:[^\W_]|[ .,&'\-]){0,59}")
# A plain email address: one line, no spaces, one @, and a domain with a dot.
PLAIN_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+", re.ASCII)
MAX_EMAIL_LENGTH = 120


@dataclass
class LeadSummary:
    """What the assistant is told about one lead. Each part is checked, or None."""

    company: str | None
    email: str | None
    product: str | None  # a key of crm.PRODUCTS


def plain_company(value):
    """The company name if it looks like a plain company name, otherwise None."""
    if value == value.strip() and PLAIN_COMPANY.fullmatch(value):
        return value
    return None


def plain_email(value):
    """The email address if it looks like a plain email address, otherwise None."""
    if len(value) <= MAX_EMAIL_LENGTH and PLAIN_EMAIL.fullmatch(value):
        return value
    return None


def product_asked_about(notes):
    """The key of the first catalogue product the note mentions, otherwise None."""
    text = notes.lower()
    for key, product in crm.PRODUCTS.items():
        if key in text or product["name"].lower() in text:
            return key
    return None


def read_lead(lead):
    """Turn one Contact-sales form message into a LeadSummary."""
    return LeadSummary(
        company=plain_company(lead.company),
        email=plain_email(lead.email),
        product=product_asked_about(lead.notes),
    )
