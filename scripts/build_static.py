"""data/*.json과 templates/를 렌더링해 정적 사이트(dist/)를 생성한다.

Usage:
    python scripts/build_static.py

로컬 미리보기(app.py), 자체 서버(Caddy 등), Cloudflare Pages 모두 같은 dist/ 결과물을 서빙한다.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DIST = ROOT / "dist"


def _load_json(filename: str) -> Any:
    """data 폴더의 JSON 파일을 UTF-8로 읽어 반환한다."""
    with (DATA_DIR / filename).open(encoding="utf-8") as file:
        return json.load(file)


def _count_for(projects: list[dict[str, Any]], value: str) -> int:
    """카테고리 값에 해당하는 프로젝트 수."""
    if value == "*":
        return len(projects)
    return sum(value in project["categories"] for project in projects)


def load_content() -> dict[str, Any]:
    """템플릿에 전달할 콘텐츠를 data/*.json에서 읽어 만든다."""
    portfolio = _load_json("portfolio.json")
    projects = portfolio["projects"]
    filters = portfolio["filters"]
    return {
        "profile": _load_json("profile.json"),
        "nav_items": _load_json("navigation.json"),
        "summary": _load_json("summary.json"),
        "competencies": _load_json("competencies.json"),
        "companies": _load_json("companies.json"),
        "stacks": _load_json("stacks.json"),
        "education": _load_json("education.json"),
        "certifications": _load_json("certifications.json"),
        "contact": _load_json("contact.json"),
        "projects": projects,
        "filters": filters,
        "counts": {item["value"]: _count_for(projects, item["value"]) for item in filters},
    }


def build() -> None:
    """index.html을 렌더링하고 정적 에셋을 dist/에 복사한다."""
    env = Environment(
        loader=FileSystemLoader(ROOT / "templates"),
        autoescape=select_autoescape(("html", "xml")),
    )

    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)

    html = env.get_template("index.html").render(**load_content())
    (DIST / "index.html").write_text(html, encoding="utf-8", newline="\n")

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
        newline="\n",
    )

    index_size = (DIST / "index.html").stat().st_size
    total_size = sum(path.stat().st_size for path in DIST.rglob("*") if path.is_file())

    print(f"Built {DIST}")
    print(f"  index.html: {index_size / 1024:.1f} KB")
    print(f"  total:      {total_size / 1024:.1f} KB")
    print("  output:     dist/")


if __name__ == "__main__":
    build()
