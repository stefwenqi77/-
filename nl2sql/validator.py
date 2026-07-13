import re


BLOCKED_KEYWORDS = (
    "insert",
    "update",
    "delete",
    "drop",
    "alter",
    "create",
    "replace",
    "truncate",
    "attach",
    "pragma",
)


def is_safe_select(sql: str) -> bool:
    normalized = re.sub(r"\s+", " ", sql.strip().lower())
    if not normalized.startswith("select "):
        return False
    if ";" in normalized:
        return False
    return not any(re.search(rf"\b{keyword}\b", normalized) for keyword in BLOCKED_KEYWORDS)
