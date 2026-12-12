"""Scoped GitHub REST helpers for JARVIS."""
import base64
import requests
import streamlit as st

API = "https://api.github.com"


def _secret(name, default=""):
    try:
        return st.secrets.get(name, default)
    except Exception:
        return default


def _request(method, path, **kwargs):
    token = _secret("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("Add GITHUB_TOKEN to Streamlit Secrets to enable GitHub.")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    response = requests.request(method, API + path, headers=headers, timeout=25, **kwargs)
    response.raise_for_status()
    return response.json() if response.content else {}


def configured_repo():
    return _secret("GITHUB_REPO", "")


def list_files(repo: str, branch: str = "main"):
    ref = _request("GET", f"/repos/{repo}/git/ref/heads/{branch}")
    sha = ref["object"]["sha"]
    commit = _request("GET", f"/repos/{repo}/git/commits/{sha}")
    tree = _request("GET", f"/repos/{repo}/git/trees/{commit['tree']['sha']}", params={"recursive": "1"})
    return [item for item in tree.get("tree", []) if item.get("type") == "blob"]


def read_file(repo: str, path: str, branch: str = "main") -> str:
    item = _request("GET", f"/repos/{repo}/contents/{path}", params={"ref": branch})
    if item.get("encoding") != "base64":
        raise RuntimeError("Unsupported GitHub file encoding.")
    return base64.b64decode(item["content"]).decode("utf-8", errors="replace")


def create_branch(repo: str, new_branch: str, base_branch: str = "main"):
    base = _request("GET", f"/repos/{repo}/git/ref/heads/{base_branch}")
    return _request("POST", f"/repos/{repo}/git/refs",
                    json={"ref": f"refs/heads/{new_branch}", "sha": base["object"]["sha"]})


def write_file(repo: str, path: str, content: str, branch: str, message: str):
    # GitHub's contents API requires the current blob SHA for an update.
    try:
        current = _request("GET", f"/repos/{repo}/contents/{path}", params={"ref": branch})
        sha = current["sha"]
    except requests.HTTPError as exc:
        if exc.response is None or exc.response.status_code != 404:
            raise
        sha = None
    payload = {"message": message, "content": base64.b64encode(content.encode()).decode(), "branch": branch}
    if sha:
        payload["sha"] = sha
    return _request("PUT", f"/repos/{repo}/contents/{path}", json=payload)


def create_pull_request(repo: str, head: str, base: str, title: str, body: str = ""):
    return _request(
        "POST",
        f"/repos/{repo}/pulls",
        json={"head": head, "base": base, "title": title, "body": body, "draft": True},
    )
