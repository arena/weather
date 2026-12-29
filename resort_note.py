"""Reads the resort's Mountain Notes. Kept apart from build.py so that a test can import it."""
import re,html
def mountain_note(page,words=12):
    """The first words of the whole notes box, headings included. None if the box is absent or empty."""
    m=re.search(r'id="mountain-notes".*?report-data flexy">(.*?)</div>\s*</div>\s*</div>',page or "",re.S)
    t=" ".join(html.unescape(re.sub(r"<[^>]+>"," ",m[1])).split()) if m else ""
    return " ".join(t.split()[:words]) or None
