import html
import re


# Tags that are always removed from user content
_DANGEROUS_TAGS = re.compile(
    r"<\s*(script|style|iframe|object|embed|form|input|button|link|meta|base)"
    r"(\s[^>]*)?>.*?</\s*\1\s*>|<\s*(script|style|iframe|object|embed|form|input|button|link|meta|base)(\s[^>]*)?/?>",
    re.IGNORECASE | re.DOTALL,
)

_HTML_TAG = re.compile(r"<[^>]+>", re.DOTALL)


def escape_text(text: str) -> str:
    """Escape special HTML characters in a string."""
    return html.escape(text, quote=True)


def strip_html_tags(text: str) -> str:
    """Remove all HTML tags without HTML-escaping entities (safe before Jinja2 autoescape)."""
    return _HTML_TAG.sub("", text).strip()


def sanitize_text(text: str) -> str:
    """Remove all HTML tags and escape the result."""
    no_tags = _HTML_TAG.sub("", text)
    return html.escape(no_tags.strip(), quote=True)


def strip_dangerous_tags(html_content: str) -> str:
    """Remove dangerous HTML tags (script, iframe, etc.) from content."""
    return _DANGEROUS_TAGS.sub("", html_content)


def safe_attribute(value: str) -> str:
    """Escape a value for use inside an HTML attribute."""
    return html.escape(str(value), quote=True)
