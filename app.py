"""김현태 포트폴리오 — FastAPI + Jinja2, JSON 기반 콘텐츠.

DB가 붙기 전까지 모든 콘텐츠는 data/*.json 에서 읽는다.
나중에 DB로 교체할 때는 load_content()만 변경하면 템플릿/라우트는 그대로 유지된다.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

app = FastAPI(title="Kim Hyuntae's Portfolio", version="1.0.0")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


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
    """템플릿과 API가 공유하는 콘텐츠 딕셔너리를 만든다."""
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


CONTENT = load_content()


@app.get("/")
def index(request: Request):
    """전체 섹션을 서버 렌더링해 반환한다."""
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context=CONTENT,
    )


@app.get("/api/projects")
def api_projects(category: str = "*"):
    """프로젝트를 JSON으로 반환한다. category로 필터링 가능."""
    valid = {item["value"] for item in CONTENT["filters"]}
    if category not in valid:
        return JSONResponse(
            status_code=400,
            content={"detail": f"Unknown category: {category}"},
        )

    projects = CONTENT["projects"]
    if category != "*":
        projects = [p for p in projects if category in p["categories"]]
    return {"category": category, "total": len(projects), "projects": projects}


@app.get("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
