import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2] / "huggingface-space"))

from fonts import rewrite_css  # noqa: E402


def test_rewrite_css_downloads_each_font_once_and_uses_file_urls(tmp_path):
    calls = []

    def fake_fetch(url):
        calls.append(url)
        return b"FONT"

    css = ("@font-face{src:url(https://fonts.gstatic.com/a.ttf)}"
           "@font-face{src:url(https://fonts.gstatic.com/a.ttf)}"
           "@font-face{src:url(https://fonts.gstatic.com/b.ttf)}")
    out = rewrite_css(css, fetch=fake_fetch, cache_dir=tmp_path)
    assert "https://" not in out
    assert out.count("file://") == 3
    assert len(calls) == 2  # duplicate url served from cache
    assert len(list(tmp_path.glob("*.ttf"))) == 2
