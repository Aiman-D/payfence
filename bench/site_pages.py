"""Finishes the copy of the website that GitHub Pages serves. See .github/workflows/site.yml.

    python -m bench.site_pages web/dist-site https://aiman-d.github.io/payfence https://payfence.onrender.com

Pages can't answer /attack from index.html the way the server does, so every page gets a file of its own.
"""
from __future__ import annotations

import sys
from pathlib import Path

from payfence.app import HEADERS, with_preview

PAGES = ("index", "attack", "test", "results", "how", "404")


def rules(server: str) -> str:
    """The server's own security policy, for a page that calls the server from another address."""
    kept = [r for r in HEADERS["Content-Security-Policy"].split("; ") if not r.startswith("frame-ancestors")]  # only works as a header
    return "; ".join(f"{r} {server}" if r.startswith("connect-src") else r for r in kept)


def finish(folder: Path, address: str, server: str) -> None:
    page = (folder / "index.html").read_text("utf-8")
    page = page.replace("<title>", f'<meta http-equiv="Content-Security-Policy" content="{rules(server)}" />\n    <title>', 1)
    for name in PAGES:
        (folder / f"{name}.html").write_text(with_preview(page, name, address.rstrip("/")), "utf-8")


if __name__ == "__main__":
    finish(Path(sys.argv[1]), sys.argv[2], sys.argv[3].rstrip("/"))
