"""Give the dashboard's scripts and styles content-based names before publishing.

    python backend/scripts/fingerprint.py <site_dir>

app.js becomes app.3f9c2a1b.js and the HTML pages point at the new names. A CDN can then
never serve an old copy of a file for a new deploy (it ignores the ?v= query string).
"""
import hashlib
import pathlib
import re
import sys

site = pathlib.Path(sys.argv[1])
REF = re.compile(r'(?P<name>[\w-]+)\.(?P<ext>js|css)\?v=\d+')

renamed = {}
for page in site.glob("*.html"):
    html = page.read_text(encoding="utf-8")

    def swap(m):
        src = site / f"{m['name']}.{m['ext']}"
        if not src.exists():
            return m.group(0)
        if src.name not in renamed:
            digest = hashlib.sha1(src.read_bytes()).hexdigest()[:8]
            renamed[src.name] = f"{m['name']}.{digest}.{m['ext']}"
            (site / renamed[src.name]).write_bytes(src.read_bytes())
        return renamed[src.name]

    page.write_text(REF.sub(swap, html), encoding="utf-8")

print(", ".join(f"{a} -> {b}" for a, b in sorted(renamed.items())))
