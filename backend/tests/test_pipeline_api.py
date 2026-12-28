"""POST /api/v1/pipeline/trigger/{job}."""

from __future__ import annotations

from app.config import settings

URL = "/api/v1/pipeline/trigger/alpha-daily"


def test_a_missing_token_is_explained(client, dev_headers, monkeypatch):
    monkeypatch.setattr(settings, "GITHUB_DISPATCH_TOKEN", None)
    response = client.post(URL, headers=dev_headers)
    assert response.status_code == 503
    assert "GITHUB_DISPATCH_TOKEN" in response.json()["error"]["message"]


def test_jobs_run_from_the_default_branch() -> None:
    assert type(settings).model_fields["GITHUB_DISPATCH_REF"].default == "develop"
