"""Read one selected Azure Repos-backed pipeline definition without writes."""
from __future__ import annotations

import json
import re
import urllib.request
from urllib.parse import quote, urlsplit
from uuid import UUID

from azure_devops_build import _read_repository
from azure_devops_environments import _NoRedirect, _token
from release_artifact import safe_name


def _read(url: str, token: str) -> dict:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc.lower() != "dev.azure.com" or parsed.fragment or parsed.query != "api-version=7.1" or not re.search(r"/_apis/build/definitions/[1-9][0-9]*$", parsed.path):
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


def inspect(organization: object, project: object, pipeline_id: object, pipeline_name: object, repository: object, *, token_provider=_token, read=_read, read_repository=_read_repository) -> dict:
    result = {"deployment_authorized": False}
    if (not isinstance(organization, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}", organization)
            or not isinstance(project, str) or not project.strip() or project != project.strip() or project in (".", "..") or len(project) > 128
            or any(char in project for char in "/\\?#%") or any(ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF for char in project)
            or type(pipeline_id) is not int or pipeline_id <= 0 or not isinstance(pipeline_name, str) or not pipeline_name.strip()
            or not isinstance(repository, dict) or set(repository) != {"provider", "organization", "project", "repository"} or repository.get("provider") != "AzureDevOps"):
        return {**result, "status": "invalid", "reason": "Explicit Azure Repos pipeline identity is required"}
    try:
        source_org, source_project, source_name = (repository[key] for key in ("organization", "project", "repository"))
        if not isinstance(source_org, str) or source_org.casefold() != organization.casefold() or not isinstance(source_project, str) or not source_project.strip() or source_project != source_project.strip() or source_project in (".", "..") or len(source_project) > 128 or any(char in source_project for char in "/\\?#%") or any(ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF for char in source_project) or not isinstance(source_name, str) or not source_name.strip():
            raise ValueError
        token = token_provider()
        if not isinstance(token, str) or not token or any(char.isspace() for char in token):
            raise ValueError
        base = f"https://dev.azure.com/{quote(organization, safe='')}/{quote(project, safe='')}"
        body = read(base + f"/_apis/build/definitions/{pipeline_id}?api-version=7.1", token)
        if not isinstance(body, dict) or type(body.get("id")) is not int or not isinstance(body.get("name"), str) or not isinstance(body.get("repository"), dict):
            raise ValueError
        if body["id"] != pipeline_id or body["name"] != pipeline_name or body["repository"].get("type") != "TfsGit":
            return {**result, "status": "mismatch"}
        repository_id = UUID(body["repository"].get("id", ""))
        if not repository_id.int:
            raise ValueError
        source_base = f"https://dev.azure.com/{quote(source_org, safe='')}/{quote(source_project, safe='')}"
        observed = read_repository(source_base + f"/_apis/git/repositories/{repository_id}?api-version=7.1", token)
        if not isinstance(observed, dict) or not isinstance(observed.get("project"), dict) or not isinstance(observed.get("name"), str) or not isinstance(observed["project"].get("name"), str):
            raise ValueError
        observed_project_id = UUID(observed["project"].get("id", ""))
        if not observed_project_id.int:
            raise ValueError
        try:
            project_id = UUID(source_project)
        except ValueError:
            project_matches = observed["project"]["name"].casefold() == source_project.casefold()
        else:
            project_matches = bool(project_id.int) and observed_project_id == project_id
        if UUID(observed.get("id", "")) != repository_id or observed["name"].casefold() != source_name.casefold() or not project_matches:
            return {**result, "status": "mismatch"}
        process = body.get("process")
        yaml_path = process.get("yamlFilename") if isinstance(process, dict) else None
        if isinstance(yaml_path, str) and yaml_path.startswith("/"):
            yaml_path = yaml_path[1:]
        if not isinstance(yaml_path, str) or not safe_name(yaml_path) or not yaml_path.lower().endswith((".yml", ".yaml")):
            yaml_path = None
        return {**result, "status": "matched-unverified", "pipeline_id": pipeline_id, "repository_id": str(repository_id), "source_project_id": str(observed_project_id), "yaml_path": yaml_path, "definition_protection_verified": False}
    except Exception:
        return {**result, "status": "unknown", "reason": "Pipeline or source repository could not be read completely"}
