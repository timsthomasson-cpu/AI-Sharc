"""Spec v2.21 (Tim, 2026-12-12): Facebook page links read from the website for S17."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import run_audit  # noqa: E402


def test_page_links_kept_share_and_plugins_dropped():
    html = """
    <a href="https://www.facebook.com/A1PlusElectricaltx/">Facebook</a>
    <a href="https://facebook.com/A1PlusElectricaltx">again</a>
    <a href="https://www.facebook.com/sharer/sharer.php?u=https://a1plus.com">Share</a>
    <iframe src="https://www.facebook.com/plugins/page.php?href=x"></iframe>
    <meta property="article:publisher" content="https://www.facebook.com/people/A-1Plus-Electrical/100063758047777/">
    <a href='https://m.facebook.com/profile.php?id=109479281336447&amp;ref=x'>p</a>
    <a href="https://www.facebook.com/groups/12345">group</a>
    <a href="https://www.facebook.com/75degreeac/posts/123">post</a>
    """
    assert run_audit.facebook_links(html) == [
        "https://www.facebook.com/A1PlusElectricaltx/",
        "https://www.facebook.com/people/A-1Plus-Electrical/100063758047777/",
        "https://www.facebook.com/profile.php?id=109479281336447",
        "https://www.facebook.com/75degreeac/",
    ]


def test_no_html():
    assert run_audit.facebook_links(None) == []
    assert run_audit.facebook_links("<p>no links</p>") == []
