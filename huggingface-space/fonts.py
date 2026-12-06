"""Download the handwriting fonts once and serve them from disk.

WeasyPrint used to fetch Google Fonts over the network on every PDF, which made
exports slow (and failed offline). Here the fonts are fetched once, with short
timeouts, cached in a local folder and referenced via file:// URLs. If the
download is impossible the PDF still renders with fallback fonts, quickly.
"""
import re
import tempfile
import urllib.request
from pathlib import Path

CSS_URL = ("https://fonts.googleapis.com/css2?family=Caveat:wght@700"
           "&family=Kalam:wght@400;700&family=Patrick+Hand&display=swap")
CACHE_DIR = Path(tempfile.gettempdir()) / "documind-fonts"
TIMEOUT = 8
_cached = None


def _get(url):
    # No browser User-Agent: Google then serves plain TTF files, which WeasyPrint reads natively.
    with urllib.request.urlopen(url, timeout=TIMEOUT) as response:  # noqa: S310 (fixed https URL)
        return response.read()


def rewrite_css(css, fetch=_get, cache_dir=CACHE_DIR):
    """Replace remote font URLs in css with downloaded local files."""
    cache_dir.mkdir(parents=True, exist_ok=True)

    def local(match):
        url = match.group(1)
        target = cache_dir / (re.sub(r"[^A-Za-z0-9]", "_", url)[-80:] + ".ttf")
        if not target.exists():
            target.write_bytes(fetch(url))
        return f"url({target.as_uri()})"

    return re.sub(r"url\((https://[^)]+)\)", local, css)


def font_css():
    """@font-face CSS using local files, or '' (fallback fonts) if unavailable."""
    global _cached
    if _cached is None:
        try:
            _cached = rewrite_css(_get(CSS_URL).decode("utf-8"))
        except Exception as error:  # network blocked, timeout, bad response
            print(f"[fonts] using fallback fonts: {type(error).__name__}: {error}")
            _cached = ""
    return _cached
