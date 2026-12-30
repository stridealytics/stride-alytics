"""Pipeline trigger endpoints — fire GitHub Actions workflow_dispatch from the UI."""

from __future__ import annotations

from typing import Any, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import Ctx, get_ctx
from app.config import settings

router = APIRouter()

JOB = Literal["alpha-daily", "weekly-picks", "daily-picks"]

_WORKFLOW: dict[str, str] = {
    "alpha-daily": "alpha-daily-run.yml",
    "weekly-picks": "weekly.yml",
    "daily-picks": "daily-picks.yml",
}

_REPO = "stridealytics/stride-alytics"


def _github_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.GITHUB_DISPATCH_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


@router.post("/trigger/{job}")
async def trigger_job(job: JOB, ctx: Ctx = Depends(get_ctx)) -> dict[str, Any]:
    """Dispatch a GitHub Actions workflow run. Requires GITHUB_DISPATCH_TOKEN in env."""
    if not settings.GITHUB_DISPATCH_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="GITHUB_DISPATCH_TOKEN is not configured. Add it to the backend environment.",
        )

    workflow = _WORKFLOW[job]
    url = f"https://api.github.com/repos/{_REPO}/actions/workflows/{workflow}/dispatches"

    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(
            url,
            headers=_github_headers(),
            json={"ref": settings.GITHUB_DISPATCH_REF},
        )

    if resp.status_code == 204:
        return {"success": True, "data": {"job": job, "status": "triggered"}}
    if resp.status_code == 404:
        raise HTTPException(status_code=404, detail=f"Workflow {workflow!r} not found on {_REPO}")
    if resp.status_code == 422:
        raise HTTPException(
            status_code=422, detail=f"Branch {settings.GITHUB_DISPATCH_REF!r} not found"
        )
    raise HTTPException(
        status_code=502,
        detail=f"GitHub returned {resp.status_code}: {resp.text[:200]}",
    )
