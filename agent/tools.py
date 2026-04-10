import json
import os
from typing import Dict, Tuple

import requests


def _required_env(name: str) -> str:
    v = os.getenv(name)
    if not v:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return v


def dispatch_workflow(workflow_file: str, ref: str, inputs: Dict[str, str]) -> Tuple[int, str]:
    """
    Triggers a GitHub Actions workflow using workflow_dispatch.

    Requires env vars:
    - GITHUB_OWNER
    - GITHUB_REPO
    - GITHUB_TOKEN
    Optional:
    - GITHUB_REF (used if ref not supplied)
    """
    owner = _required_env("GITHUB_OWNER")
    repo = _required_env("GITHUB_REPO")
    token = _required_env("GITHUB_TOKEN")

    if not ref:
        ref = os.getenv("GITHUB_REF", "main")

    url = f"https://api.github.com/repos/{owner}/{repo}/actions/workflows/{workflow_file}/dispatches"

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
    }

    # GitHub requires workflow_dispatch inputs to be strings
    safe_inputs = {k: "" if v is None else str(v) for k, v in inputs.items()}

    payload = {"ref": ref, "inputs": safe_inputs}
    resp = requests.post(url, headers=headers, data=json.dumps(payload), timeout=30)

    # On success GitHub returns 204 No Content
    if resp.status_code == 204:
        return resp.status_code, ""
    return resp.status_code, resp.text