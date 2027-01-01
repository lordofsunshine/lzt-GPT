import re

BB_CODE_RE = re.compile(
    r"\[/?(?:b|i|u|s|url|img|video|media|quote|code|spoiler|color|size|font|list|user|attach|email|hide|php|html|table|tr|td|center|left|right|align)\b[^\]]*\]",
    re.IGNORECASE,
)
DOMAIN_RE = re.compile(
    r"(?i)(?:\b(?:https?://|www\.)[^\s]+|\b(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/\S*)?)"
)
MENTION_RE = re.compile(r"(?<![\w@])@[A-Za-z0-9_]{2,}")
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
MARKDOWN_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def has_forbidden_content(text):
    if not text:
        return False
    return bool(
        BB_CODE_RE.search(text)
        or DOMAIN_RE.search(text)
        or MENTION_RE.search(text)
        or EMAIL_RE.search(text)
        or MARKDOWN_LINK_RE.search(text)
    )


def remove_markdown(text):
    text = re.sub(r"\*\*(.*?)\*\*", r"\1", text)
    text = re.sub(r"__(.*?)__", r"\1", text)
    text = re.sub(r"~~(.*?)~~", r"\1", text)
    text = re.sub(r"`([^`\n]*)`", r"\1", text)
    text = re.sub(r"(?<!\w)\*([^*\n]+)\*(?!\w)", r"\1", text)
    text = re.sub(r"(?<!\w)_([^_\n]+)_(?!\w)", r"\1", text)
    return text
