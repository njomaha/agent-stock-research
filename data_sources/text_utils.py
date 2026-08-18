"""HTML-to-text and 'Item 1A Risk Factors' section extraction for SEC filings."""
import re

from bs4 import BeautifulSoup

# Cap extracted section length so LLM prompts stay bounded on huge filings.
MAX_SECTION_CHARS = 40_000


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style"]):
        tag.decompose()
    text = soup.get_text(separator="\n")
    # collapse excessive blank lines/whitespace left over from table layouts
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


_ITEM_1A_START = re.compile(r"item\s+1a\.?\s+risk\s+factors", re.IGNORECASE)
_ITEM_1A_END = re.compile(
    r"item\s+1b\.?\s+unresolved|item\s+2\.?\s+(properties|unregistered|management)",
    re.IGNORECASE,
)


def extract_item_1a(full_text: str) -> str:
    """Best-effort extraction of the Risk Factors section from a 10-K/10-Q text dump.

    Filings usually list "Item 1A" twice (table of contents, then the actual
    section) -- we take the last start match before a plausible end match so
    we skip the TOC entry.
    """
    starts = list(_ITEM_1A_START.finditer(full_text))
    if not starts:
        return ""
    ends = list(_ITEM_1A_END.finditer(full_text))

    # Prefer the start match that has an end match after it with the largest gap
    # (the real section body, not a one-line TOC reference).
    best_start, best_end, best_len = None, None, -1
    for s in starts:
        following_ends = [e for e in ends if e.start() > s.end()]
        end_pos = following_ends[0].start() if following_ends else len(full_text)
        length = end_pos - s.end()
        if length > best_len:
            best_start, best_end, best_len = s, end_pos, length

    if best_start is None:
        return ""

    section = full_text[best_start.end():best_end].strip()
    return section[:MAX_SECTION_CHARS]
