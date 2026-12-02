"""Render the FastAPI/Jinja portfolio into a static ``dist/`` directory.

Usage:
    python scripts/build_static.py

The FastAPI app stays available for local preview, while Cloudflare Pages can
serve the generated ``dist/`` output without running Python on the server.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"

# Allow ``python scripts/build_static.py`` to import the project root module.
sys.path.insert(0, str(ROOT))

from app import CONTENT, templates  # noqa: E402


def build() -> None:
    """Render index.html and copy the static assets into dist/."""
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)

    html = templates.env.get_template("index.html").render(**CONTENT)
    (DIST / "index.html").write_text(html, encoding="utf-8")

    shutil.copytree(ROOT / "static", DIST / "static")

    # Cloudflare Pages reads _headers from the output directory.
    # HTML is always revalidated; static assets get a short shared cache.
    (DIST / "_headers").write_text(
        "/static/*\n"
        "  Cache-Control: public, max-age=3600\n"
        "\n"
        "/*\n"
        "  Cache-Control: public, max-age=0, must-revalidate\n"
        "  X-Content-Type-Options: nosniff\n"
        "  Referrer-Policy: strict-origin-when-cross-origin\n",
        encoding="utf-8",
    )

    index_size = (DIST / "index.html").stat().st_size
    total_size = sum(path.stat().st_size for path in DIST.rglob("*") if path.is_file())

    print(f"Built {DIST}")
    print(f"  index.html: {index_size / 1024:.1f} KB")
    print(f"  total:      {total_size / 1024:.1f} KB")
    print("  output:     dist/")


if __name__ == "__main__":
    build()
