"""19 Dec 2026 email check: Cloudflare-protected addresses are read; for-sale lead pages are PARKED."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import run_audit  # noqa: E402


def _encode(addr, key=0x42):
    return "%02x" % key + "".join("%02x" % (ord(c) ^ key) for c in addr)


def test_cloudflare_protected_email_is_read():
    h = _encode("admin@spacecityhvac.com")
    html = ('<a href="/cdn-cgi/l/email-protection#%s"><span class="__cf_email__" data-cfemail="%s">'
            '[email&#160;protected]</span></a>' % (h, h))
    assert run_audit._mailto_emails(html) == ["admin@spacecityhvac.com"]


def test_plain_mailto_still_read():
    assert run_audit._mailto_emails('<a href="mailto:office@firm.com">mail</a>') == ["office@firm.com"]


def test_for_sale_lead_page_is_parked_whatever_its_length():
    text = ("HVAC REPAIR. Call now (877) 659-0184. " * 80 +
            "Parked domain, buy it here. Links to independent local providers, no affiliation with prior owner "
            "or business. This domain is actively listed for sale.")
    assert run_audit.is_parked_page(text, "https://motherandsonac.com/")


def test_real_site_not_parked():
    assert not run_audit.is_parked_page("Mother and Son AC. Call (713) 555-0100. " * 80, "https://example.com/")
