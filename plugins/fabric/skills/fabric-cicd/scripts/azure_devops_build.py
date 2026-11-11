"""Read a selected Azure DevOps build; artifact provenance remains unverified."""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from urllib.parse import quote, urlsplit
from uuid import UUID

sys.dont_write_bytecode = True
from azure_devops_environments import _NoRedirect, _token


def _read(url: str, token: str) -> dict:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc.lower() != "dev.azure.com" or parsed.fragment or parsed.query != "api-version=7.1" or not re.search(r"/_apis/build/builds/[1-9][0-9]*$", parsed.path):
        raise ValueError
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json"}, method="GET")
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError
        raw = response.read(5 * 1024 * 1024 + 1)
        if len(raw) > 5 * 1024 * 1024:
            raise ValueError
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise ValueError
        return body


def _read_repository(url: str, token: str) -> dict:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc.lower() != "dev.azure.com" or parsed.fragment or parsed.query != "api-version=7.1" or not re.search(r"/_apis/git/repositories/[0-9a-f-]{36}$", parsed.path):
        raise ValueError
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json"}, method="GET")
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError
        raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise ValueError
        return body


def inspect(organization: object, project: object, requirement: object, *, source_repository=None, token_provider=_token, read=_read, read_repository=_read_repository) -> dict:
    if not isinstance(organization, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}", organization) or not isinstance(project, str) or not project.strip() or project != project.strip() or project in (".", "..") or len(project) > 128 or any(char in project for char in "/\\?#%") or any(ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF for char in project):
        return {"status": "invalid", "reason": "Explicit Azure DevOps organization and project names are required"}
    if not isinstance(requirement, dict) or set(requirement) != {"build_id", "definition_id", "repository_id", "branch", "revision"}:
        return {"status": "invalid", "reason": "Explicit build provenance inputs are required"}
    build, definition, branch, revision = (requirement[key] for key in ("build_id", "definition_id", "branch", "revision"))
    try:
        repository = UUID(requirement["repository_id"])
        if not repository.int or type(build) is not int or build <= 0 or type(definition) is not int or definition <= 0 or not isinstance(branch, str) or not re.fullmatch(r"refs/heads/[A-Za-z0-9][A-Za-z0-9._/-]*", branch) or ".." in branch or not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{40}", revision):
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        return {"status": "invalid", "reason": "Build provenance inputs are invalid"}
    try:
        token = token_provider()
        if not isinstance(token, str) or not token or any(char.isspace() for char in token):
            raise ValueError
        url = f"https://dev.azure.com/{quote(organization, safe='')}/{quote(project, safe='')}/_apis/build/builds/{build}?api-version=7.1"
        body = read(url, token)
        if not isinstance(body, dict) or type(body.get("id")) is not int or not isinstance(body.get("definition"), dict) or type(body["definition"].get("id")) is not int or not isinstance(body.get("repository"), dict):
            raise ValueError
        observed_repo = UUID(body["repository"].get("id", ""))
        if body.get("deleted") is True or body["id"] != build or body["definition"]["id"] != definition or body["repository"].get("type") != "TfsGit" or observed_repo != repository or body.get("sourceBranch") != branch or body.get("sourceVersion") != revision or body.get("status") != "completed" or body.get("result") != "succeeded":
            return {"status": "mismatch", "artifact_provenance_verified": False, "deployment_authorized": False}
    except Exception:
        return {"status": "unknown", "reason": "Build metadata could not be read or verified", "artifact_provenance_verified": False, "deployment_authorized": False}
    source_match = "not-inspected"
    if source_repository is not None:
        source_match = "unknown"
        try:
            if not isinstance(source_repository, dict) or set(source_repository) != {"provider", "organization", "project", "repository"} or source_repository["provider"] != "AzureDevOps":
                raise ValueError
            org, project_name, name = (source_repository[key] for key in ("organization", "project", "repository"))
            if not isinstance(org, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}", org) or not isinstance(project_name, str) or not project_name.strip() or project_name != project_name.strip() or project_name in (".", "..") or len(project_name) > 128 or any(char in project_name for char in "/\\?#%") or any(ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF for char in project_name) or not isinstance(name, str) or not name.strip():
                raise ValueError
            if org.casefold() != organization.casefold():
                raise ValueError
            url = f"https://dev.azure.com/{quote(org, safe='')}/{quote(project_name, safe='')}/_apis/git/repositories/{repository}?api-version=7.1"
            observed = read_repository(url, token)
            if not isinstance(observed, dict) or not isinstance(observed.get("name"), str) or not isinstance(observed.get("project"), dict) or not isinstance(observed["project"].get("name"), str):
                raise ValueError
            try:
                expected_project_id = UUID(project_name)
            except ValueError:
                project_matches = observed["project"]["name"].casefold() == project_name.casefold()
            else:
                project_matches = bool(expected_project_id.int) and UUID(observed["project"].get("id", "")) == expected_project_id
            if UUID(observed.get("id", "")) != repository or observed["name"].casefold() != name.casefold() or not project_matches:
                source_match = "mismatch"
            else:
                source_match = "matched-unverified"
        except Exception:
            pass
    status = "mismatch" if source_match == "mismatch" else "observed-partial" if source_match == "unknown" else "matched-unverified"
    return {"status": status, "source_repository_match": source_match, "artifact_provenance_verified": False, "deployment_authorized": False}
