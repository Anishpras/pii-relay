"""Local candidate detection. A person reviews the resulting view before release."""
import re
import secrets

COLUMNS = {
    "name": "name", "full name": "name", "customer name": "name",
    "email": "email", "e-mail": "email", "phone": "phone", "mobile": "phone",
    "id": "id", "ssn": "id", "customer id": "id", "address": "private",
}
RULES = [
    ("email", r"[\w.+%'-]+@[\w.-]+\.[\w-]+"),
    ("id", r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)|\b[A-Z]{5}\d{4}[A-Z]\b"),
    ("id", r"(?i:\b(?:account|passport|id|ssn|tax id)\s*[:#=]\s*[\w-]+)"),
    ("phone", r"(?<!\w)\+?\(?\d(?:[ ().-]{0,4}\d){7,18}(?!\w)"),
    ("name", r"\b[A-Z](?:[^\W\d_]+(?:['’-][^\W\d_]+)?|['’-][^\W\d_]+)(?:[ \t]+[A-Z](?:[^\W\d_]+(?:['’-][^\W\d_]+)?|['’-][^\W\d_]+)){1,3}\b"),
]
PATTERNS = [(kind, re.compile(pattern)) for kind, pattern in RULES]


def aliases(source):
    pool = [f"{a} {b}" for a in ("Adam", "Mira", "Kai", "Amara", "Theo", "Priya", "Jason", "Zara")
            for b in ("Bennett", "Patel", "Reed", "Morgan", "Park", "Santos", "Wells", "Silva")]
    secrets.SystemRandom().shuffle(pool)
    words = set(re.findall(r"\w+", source.casefold()))
    return [name for name in pool if words.isdisjoint(name.casefold().split())]


def split(text, column="", terms=()):
    if column and text:
        return [dict(kind=column, value=text)]
    spans = []
    for term in terms:
        if term:
            spans.extend((m.start(), m.end(), "private")
                         for m in re.finditer(re.escape(term), text, re.I))
    for kind, pattern in PATTERNS:
        spans.extend((m.start(), m.end(), kind) for m in pattern.finditer(text))
    # Merge overlapping detections so a partial match cannot expose a suffix.
    merged = []
    for start, end, kind in sorted(spans):
        if merged and start < merged[-1][1]:
            prev, stop, label = merged.pop()
            merged.append((prev, max(end, stop), label if label == kind or (start == prev and stop == end) else "private"))
        else:
            merged.append((start, end, kind))
    parts, cursor = [], 0
    for start, end, kind in merged:
        if start > cursor:
            parts.append(dict(kind="literal", value=text[cursor:start]))
        parts.append(dict(kind=kind, value=text[start:end]))
        cursor = end
    if cursor < len(text):
        parts.append(dict(kind="literal", value=text[cursor:]))
    return parts
