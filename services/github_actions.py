import os

import requests

REPO = os.getenv("GITHUB_REPO", "2026-LangChain-Personal-Agent-Hackathon/rebook-guard")
WORKFLOW_FILE = "cloud-watch.yml"


def is_github_token_configured() -> bool:
    token = os.getenv("GITHUB_TOKEN", "").strip()
    return bool(token and token != "your_github_pat_with_actions_write")


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {os.getenv('GITHUB_TOKEN', '').strip()}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def get_cloud_watch_state() -> tuple[bool, str]:
    """GitHub Actions 24/7 클라우드 감시 워크플로우의 현재 활성 상태를 조회합니다."""
    if not is_github_token_configured():
        return False, "unconfigured"
    url = f"https://api.github.com/repos/{REPO}/actions/workflows/{WORKFLOW_FILE}"
    resp = requests.get(url, headers=_headers(), timeout=10)
    resp.raise_for_status()
    state = resp.json().get("state", "unknown")
    return state == "active", state


def set_cloud_watch_enabled(enable: bool) -> None:
    """GitHub Actions 24/7 클라우드 감시 워크플로우를 켜거나(enable) 끕니다(disable)."""
    action = "enable" if enable else "disable"
    url = f"https://api.github.com/repos/{REPO}/actions/workflows/{WORKFLOW_FILE}/{action}"
    resp = requests.put(url, headers=_headers(), timeout=10)
    resp.raise_for_status()
