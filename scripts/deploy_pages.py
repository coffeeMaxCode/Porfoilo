"""Deploy ``dist/`` to Cloudflare Pages without Node or Wrangler.

Cloudflare's Direct Upload API needs four steps:

1. Get a short-lived upload JWT for the Pages project.
2. Upload missing asset blobs (or all of them for a small site).
3. Register the asset hashes.
4. Create a deployment with a manifest that maps paths to hashes.

The asset key is deliberately unusual::

    blake3(base64(file_contents) + extension_without_dot).hex()[:32]

This script uses only the Python standard library. Run it from the repository
root after building ``dist/``::

    python scripts/build_static.py
    python scripts/deploy_pages.py

Environment variables:

    CLOUDFLARE_API_TOKEN   API token with "Cloudflare Pages: Edit" permission
    CLOUDFLARE_ACCOUNT_ID  Cloudflare account ID
    CLOUDFLARE_PAGES_PROJECT  optional, defaults to "porfoilo"
    CLOUDFLARE_PAGES_BRANCH   optional, defaults to "main"
    CLOUDFLARE_PAGES_DIR      optional, defaults to "dist"
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:  # ``python -m scripts.deploy_pages``
    from .blake3_pure import blake3_hex
except ImportError:  # ``python scripts/deploy_pages.py``
    from blake3_pure import blake3_hex

API_BASE = "https://api.cloudflare.com/client/v4"
MAX_FILE_SIZE = 25 * 1024 * 1024
MAX_ASSETS = 20_000
UPLOAD_BATCH_SIZE = 500

# These files are deployment configuration, not static assets.
IGNORED_ASSET_PATHS = {
    "_headers",
    "_redirects",
    "_worker.js",
    "_routes.json",
}
IGNORED_ASSET_DIRS = {
    ".git",
    ".wrangler",
    "functions",
    "node_modules",
}


class CloudflareError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status: Optional[int] = None,
        errors: Optional[Iterable[Dict[str, Any]]] = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.errors = list(errors or [])


def _error_text(payload: Any) -> str:
    if not isinstance(payload, dict):
        return str(payload)[:500]
    errors = payload.get("errors") or []
    if errors:
        parts = []
        for error in errors:
            if isinstance(error, dict):
                code = error.get("code")
                message = error.get("message") or "Unknown error"
                parts.append(f"{code}: {message}" if code else str(message))
            else:
                parts.append(str(error))
        return "; ".join(parts)
    return str(payload)[:500]


def _request(
    method: str,
    path: str,
    token: str,
    *,
    json_body: Any = None,
    body: Optional[bytes] = None,
    content_type: Optional[str] = None,
) -> Any:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "porfoilo-pages-deploy/1.0",
    }

    if json_body is not None:
        body = json.dumps(json_body, separators=(",", ":")).encode("utf-8")
        content_type = "application/json"
    if body is not None:
        headers["Content-Type"] = content_type or "application/octet-stream"

    request = urllib.request.Request(
        API_BASE + path,
        data=body,
        headers=headers,
        method=method,
    )

    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            payload = response.read()
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        try:
            parsed = json.loads(payload)
        except (TypeError, ValueError):
            parsed = {"errors": [{"message": payload.decode("utf-8", "replace")[:500]}]}
        raise CloudflareError(
            f"Cloudflare API {method} {path} failed (HTTP {exc.code}): "
            f"{_error_text(parsed)}",
            status=exc.code,
            errors=parsed.get("errors") if isinstance(parsed, dict) else None,
        ) from exc
    except urllib.error.URLError as exc:
        raise CloudflareError(
            f"Could not reach Cloudflare API: {exc.reason}"
        ) from exc

    try:
        parsed = json.loads(payload)
    except (TypeError, ValueError) as exc:
        raise CloudflareError(
            f"Cloudflare API {method} {path} returned non-JSON data: "
            f"{payload[:300]!r}"
        ) from exc

    if not isinstance(parsed, dict) or not parsed.get("success"):
        raise CloudflareError(
            f"Cloudflare API {method} {path} failed: {_error_text(parsed)}",
            errors=parsed.get("errors") if isinstance(parsed, dict) else None,
        )

    return parsed.get("result")


def _project_path(account_id: str, project_name: str) -> str:
    return f"/accounts/{account_id}/pages/projects/{project_name}"


def _ensure_project(
    account_id: str,
    project_name: str,
    branch: str,
    token: str,
) -> None:
    path = _project_path(account_id, project_name)
    try:
        project = _request("GET", path, token)
    except CloudflareError as exc:
        if exc.status != 404:
            raise
        print(f"Creating Cloudflare Pages project '{project_name}'...")
        _request(
            "POST",
            f"/accounts/{account_id}/pages/projects",
            token,
            json_body={"name": project_name, "production_branch": branch},
        )
        print("Project created.")
        return

    actual_branch = project.get("production_branch") if isinstance(project, dict) else None
    if actual_branch and actual_branch != branch:
        print(
            f"Setting production branch '{branch}' "
            f"(was '{actual_branch}')..."
        )
        _request(
            "PATCH",
            path,
            token,
            json_body={"production_branch": branch},
        )
    else:
        print(f"Using Cloudflare Pages project '{project_name}'.")


def _is_ignored_asset(relative_path: str) -> bool:
    if relative_path in IGNORED_ASSET_PATHS:
        return True
    if relative_path == ".DS_Store" or relative_path.endswith("/.DS_Store"):
        return True
    parts = relative_path.split("/")
    return any(part in IGNORED_ASSET_DIRS for part in parts)


def _asset_hash(data: bytes, relative_path: str) -> str:
    extension = Path(relative_path).suffix[1:]
    encoded = base64.b64encode(data)
    return blake3_hex(encoded + extension.encode("ascii"))[:32]


def _content_type(relative_path: str) -> str:
    guessed, _ = mimetypes.guess_type(relative_path)
    return guessed or "application/octet-stream"


def _collect_assets(root: Path) -> List[Dict[str, Any]]:
    assets: List[Dict[str, Any]] = []

    for file_path in sorted(root.rglob("*")):
        if not file_path.is_file():
            continue
        relative_path = file_path.relative_to(root).as_posix()
        if _is_ignored_asset(relative_path):
            continue

        size = file_path.stat().st_size
        if size > MAX_FILE_SIZE:
            raise CloudflareError(
                f"Asset '{relative_path}' is {size} bytes; "
                "Cloudflare Pages allows at most 25 MiB per file."
            )

        data = file_path.read_bytes()
        assets.append(
            {
                "path": relative_path,
                "data": data,
                "hash": _asset_hash(data, relative_path),
                "content_type": _content_type(relative_path),
            }
        )

    if not assets:
        raise CloudflareError(
            f"No deployable files found in {root}. Run scripts/build_static.py first."
        )
    if len(assets) > MAX_ASSETS:
        raise CloudflareError(
            f"{len(assets)} assets found; Cloudflare Pages allows at most "
            f"{MAX_ASSETS} files."
        )

    return assets


def _get_upload_token(account_id: str, project_name: str, token: str) -> str:
    result = _request(
        "GET",
        f"{_project_path(account_id, project_name)}/upload-token",
        token,
    )
    if not isinstance(result, dict) or not result.get("jwt"):
        raise CloudflareError("Cloudflare did not return a Pages upload token.")
    return str(result["jwt"])


def _missing_hashes(hashes: Sequence[str], jwt: str) -> Optional[set]:
    try:
        result = _request(
            "POST",
            "/pages/assets/check-missing",
            jwt,
            json_body={"hashes": list(hashes)},
        )
    except CloudflareError as exc:
        # This endpoint is an optimization. If it is unavailable, uploading all
        # assets still works.
        print(f"Warning: could not check existing assets: {exc}")
        return None

    if isinstance(result, dict):
        result = result.get("hashes") or result.get("missing") or []
    return set(result or [])


def _upload_assets(assets: Sequence[Dict[str, Any]], jwt: str) -> None:
    if not assets:
        print("All assets already exist in Cloudflare's asset store.")
        return

    for start in range(0, len(assets), UPLOAD_BATCH_SIZE):
        batch = assets[start : start + UPLOAD_BATCH_SIZE]
        payload = [
            {
                "base64": True,
                "key": asset["hash"],
                "metadata": {"contentType": asset["content_type"]},
                "value": base64.b64encode(asset["data"]).decode("ascii"),
            }
            for asset in batch
        ]
        _request("POST", "/pages/assets/upload", jwt, json_body=payload)
        print(
            f"Uploaded assets {start + 1}-{start + len(batch)} "
            f"of {len(assets)}."
        )


def _upsert_hashes(hashes: Sequence[str], jwt: str) -> None:
    try:
        _request(
            "POST",
            "/pages/assets/upsert-hashes",
            jwt,
            json_body={"hashes": list(hashes)},
        )
    except CloudflareError as exc:
        # Wrangler treats this as a non-fatal cache optimization.
        print(f"Warning: could not register asset hashes: {exc}")


def _multipart_body(
    parts: Sequence[Tuple[str, Optional[str], bytes, Optional[str]]],
) -> Tuple[str, bytes]:
    boundary = "----PorfoiloPages" + uuid.uuid4().hex
    chunks: List[bytes] = []

    for name, filename, content, part_type in parts:
        chunks.append(f"--{boundary}\r\n".encode("ascii"))
        if filename is None:
            chunks.append(
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode(
                    "ascii"
                )
            )
        else:
            chunks.append(
                (
                    f'Content-Disposition: form-data; name="{name}"; '
                    f'filename="{filename}"\r\n'
                ).encode("ascii")
            )
            chunks.append(
                f"Content-Type: {part_type or 'application/octet-stream'}\r\n\r\n".encode(
                    "ascii"
                )
            )
        chunks.append(content)
        chunks.append(b"\r\n")

    chunks.append(f"--{boundary}--\r\n".encode("ascii"))
    return boundary, b"".join(chunks)


def _deployment_parts(
    root: Path,
    manifest: Dict[str, str],
    branch: str,
) -> List[Tuple[str, Optional[str], bytes, Optional[str]]]:
    parts: List[Tuple[str, Optional[str], bytes, Optional[str]]] = [
        (
            "manifest",
            None,
            json.dumps(manifest, separators=(",", ":")).encode("utf-8"),
            None,
        ),
        ("branch", None, branch.encode("utf-8"), None),
        ("commit_dirty", None, b"true", None),
        ("commit_message", None, b"Direct upload from Termux", None),
    ]

    config_files = (
        ("_headers", "text/plain"),
        ("_redirects", "text/plain"),
        ("_routes.json", "application/json"),
        ("_worker.js", "application/javascript"),
    )
    for filename, content_type in config_files:
        config_path = root / filename
        if config_path.is_file():
            parts.append(
                (filename, filename, config_path.read_bytes(), content_type)
            )

    return parts


def _create_deployment(
    account_id: str,
    project_name: str,
    token: str,
    root: Path,
    manifest: Dict[str, str],
    branch: str,
) -> Dict[str, Any]:
    boundary, body = _multipart_body(
        _deployment_parts(root, manifest, branch)
    )
    result = _request(
        "POST",
        f"{_project_path(account_id, project_name)}/deployments",
        token,
        body=body,
        content_type=f"multipart/form-data; boundary={boundary}",
    )
    if not isinstance(result, dict) or not result.get("id"):
        raise CloudflareError("Cloudflare did not return a deployment ID.")
    return result


def _wait_for_deployment(
    account_id: str,
    project_name: str,
    deployment_id: str,
    token: str,
) -> Dict[str, Any]:
    deadline = time.time() + 120
    last: Dict[str, Any] = {}
    saw_file_count = False
    waiting_message_shown = False

    while time.time() < deadline:
        result = _request(
            "GET",
            f"{_project_path(account_id, project_name)}/deployments/{deployment_id}",
            token,
        )
        if not isinstance(result, dict):
            return last
        last = result

        file_count = result.get("file_count")
        if file_count is not None:
            saw_file_count = True
            if file_count > 0:
                return result

        stage = result.get("latest_stage") or {}
        status = stage.get("status")
        if status in {"failure", "canceled"}:
            raise CloudflareError(
                f"Deployment {deployment_id} ended with status '{status}'."
            )

        if not saw_file_count:
            # Some API responses omit file_count; the deployment itself already
            # succeeded, so do not poll forever.
            return result

        if not waiting_message_shown:
            print("Waiting for Cloudflare to attach uploaded assets...")
            waiting_message_shown = True
        time.sleep(2)

    print("Warning: timed out waiting for file_count; reporting deployment as-is.")
    return last


def deploy(
    *,
    token: str,
    account_id: str,
    project_name: str,
    branch: str,
    root: Path,
) -> Dict[str, Any]:
    _ensure_project(account_id, project_name, branch, token)

    assets = _collect_assets(root)
    print(f"Found {len(assets)} deployable assets in {root}.")

    jwt = _get_upload_token(account_id, project_name, token)
    hashes = [asset["hash"] for asset in assets]
    missing = _missing_hashes(hashes, jwt)
    if missing is None:
        to_upload = assets
    else:
        to_upload = [asset for asset in assets if asset["hash"] in missing]
        print(f"{len(assets) - len(to_upload)} assets already uploaded.")

    _upload_assets(to_upload, jwt)
    _upsert_hashes(hashes, jwt)

    manifest = {f"/{asset['path']}": asset["hash"] for asset in assets}
    deployment = _create_deployment(
        account_id,
        project_name,
        token,
        root,
        manifest,
        branch,
    )
    deployment_id = str(deployment["id"])
    print(f"Deployment created: {deployment_id}")

    final = _wait_for_deployment(
        account_id,
        project_name,
        deployment_id,
        token,
    )

    file_count = final.get("file_count")
    if file_count is not None:
        print(f"Deployment file count: {file_count}")

    return final


def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Deploy dist/ to Cloudflare Pages using the Direct Upload API."
    )
    parser.add_argument(
        "--project",
        default=os.environ.get("CLOUDFLARE_PAGES_PROJECT", "porfoilo"),
        help="Pages project name (default: CLOUDFLARE_PAGES_PROJECT or porfoilo)",
    )
    parser.add_argument(
        "--branch",
        default=os.environ.get("CLOUDFLARE_PAGES_BRANCH", "main"),
        help="Deployment branch (default: CLOUDFLARE_PAGES_BRANCH or main)",
    )
    parser.add_argument(
        "--dir",
        default=os.environ.get("CLOUDFLARE_PAGES_DIR", "dist"),
        help="Static output directory (default: CLOUDFLARE_PAGES_DIR or dist)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)
    token = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
    account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    root = Path(args.dir).resolve()

    if not token:
        print(
            "CLOUDFLARE_API_TOKEN is not set. Create a token with "
            "'Cloudflare Pages: Edit' permission and export it first.",
            file=sys.stderr,
        )
        return 2
    if not account_id:
        print(
            "CLOUDFLARE_ACCOUNT_ID is not set. Export your Cloudflare account ID.",
            file=sys.stderr,
        )
        return 2
    if not root.is_dir():
        print(
            f"Static directory not found: {root}\n"
            "Run 'python scripts/build_static.py' first.",
            file=sys.stderr,
        )
        return 2

    started = time.time()
    try:
        deployment = deploy(
            token=token,
            account_id=account_id,
            project_name=args.project,
            branch=args.branch,
            root=root,
        )
    except CloudflareError as exc:
        print(f"Deployment failed: {exc}", file=sys.stderr)
        return 1

    production_url = f"https://{args.project}.pages.dev"
    deployment_url = deployment.get("url")
    elapsed = time.time() - started
    print(f"Deployed successfully in {elapsed:.1f}s.")
    print(f"Production URL: {production_url}")
    if deployment_url and deployment_url != production_url:
        print(f"Deployment URL: {deployment_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
