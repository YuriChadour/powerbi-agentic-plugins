"""Retrieve a selected source artifact without granting release authority.

The expected download host is an explicit, separately reviewed input. Signed
URLs and downloaded contents must never be printed or retained in reports.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import ipaddress
import json
import re
import stat
import sys
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from uuid import UUID

sys.dont_write_bytecode = True
from azure_devops_environments import _NoRedirect, _token
from azure_devops_build import inspect as inspect_build
from build_provenance import inspect as inspect_provenance
from release_artifact import MAX_TOTAL
from strict_json import loads as strict_loads
from validate_managed_items import validate as validate_managed
from validate_target_contract import validate as validate_contract

MAX_DOWNLOAD = MAX_TOTAL + 32 * 1024 * 1024


def _metadata(url: str, token: str) -> dict:
    parsed = urlsplit(url)
    query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
    if (parsed.scheme != "https" or parsed.netloc.lower() != "dev.azure.com" or parsed.fragment
            or not re.search(r"/_apis/pipelines/[1-9][0-9]*/runs/[1-9][0-9]*/artifacts$", parsed.path)
            or set(query) != {"api-version", "artifactName", "$expand"}
            or query["api-version"] != ["7.1"] or query["$expand"] != ["signedContent"]
            or len(query["artifactName"]) != 1):
        raise ValueError
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json"}, method="GET")
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError
        raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError
        body = strict_loads(raw)
        if not isinstance(body, dict):
            raise ValueError
        return body


def _download(url: str) -> bytes:
    # The signed URL is itself a credential; never forward the Azure DevOps token.
    request = urllib.request.Request(url, headers={"Accept": "application/zip"}, method="GET")
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=60) as response:
        if response.status != 200:
            raise ValueError
        data = response.read(MAX_DOWNLOAD + 1)
        if len(data) > MAX_DOWNLOAD:
            raise ValueError
        return data


def _unpack(data: bytes) -> tuple[bytes, dict]:
    if not isinstance(data, bytes) or len(data) > MAX_DOWNLOAD:
        raise ValueError
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        infos = archive.infolist()
        names = [item.filename for item in infos]
        if len(names) != 2 or set(names) != {"fabric-source.zip", "build-metadata.json"}:
            raise ValueError
        if any(item.is_dir() or stat.S_IFMT(item.external_attr >> 16) not in (0, stat.S_IFREG) for item in infos):
            raise ValueError
        if archive.getinfo("fabric-source.zip").file_size > MAX_TOTAL + 16 * 1024 * 1024 or archive.getinfo("build-metadata.json").file_size > 1024 * 1024:
            raise ValueError
        snapshot = archive.read("fabric-source.zip")
        metadata = strict_loads(archive.read("build-metadata.json"))
        if not isinstance(metadata, dict):
            raise ValueError
        return snapshot, metadata


def _review_matches(review: object, requirement: dict, organization: str, project: str, target: object, managed: object, digest: str | None = None) -> bool:
    try:
        if not isinstance(review, dict) or type(review.get("version")) is not int or review["version"] != 1 or review.get("status") != "plan-unverified" or review.get("scope") != "source-snapshot-only":
            return False
        if review.get("queue_authorized") is not False or review.get("deployment_authorized") is not False or review.get("pipeline_protection_verified") is not False:
            return False
        canonical = lambda value: hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()
        expected = {"organization": organization, "project": project, "pipeline_id": requirement["definition_id"], "source_branch": requirement["branch"], "source_revision": requirement["revision"], "target_contract_sha256": canonical(target), "managed_contract_sha256": canonical(managed)}
        if any(review.get(key) != value for key, value in expected.items()) or UUID(review.get("repository_id", "")) != UUID(requirement["repository_id"]):
            return False
        snapshot_digest = review.get("snapshot_sha256")
        if not isinstance(snapshot_digest, str) or not re.fullmatch(r"[a-f0-9]{64}", snapshot_digest) or (digest is not None and digest != snapshot_digest):
            return False
        assets = review.get("committed_asset_sha256")
        if not isinstance(assets, dict) or not assets or any(not isinstance(key, str) or not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value) for key, value in assets.items()):
            return False
        return True
    except (ValueError, TypeError, KeyError, AttributeError):
        return False


def _queue_result_matches(result: object, review: dict, requirement: dict) -> bool:
    fields = {"status", "run_id", "source_revision", "expected_snapshot_sha256", "review_sha256", "external_write_attempted", "artifact_provenance_verified", "deployment_authorized"}
    if not isinstance(result, dict) or set(result) != fields:
        return False
    review_hash = hashlib.sha256(json.dumps(review, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()
    return (result["status"] == "queued-unverified" and type(result["run_id"]) is int and result["run_id"] == requirement["build_id"]
            and result["source_revision"] == requirement["revision"] and result["expected_snapshot_sha256"] == review["snapshot_sha256"]
            and result["review_sha256"] == review_hash and result["external_write_attempted"] is True
            and result["artifact_provenance_verified"] is False and result["deployment_authorized"] is False)


def fetch(organization: object, project: object, requirement: object, source_repository: object, expected_managed: object, expected_host: object, *, token_provider=_token, metadata_reader=_metadata, downloader=_download, build_reader=inspect_build, now=None, reviewed_plan=None, target=None, queue_result=None) -> tuple[dict, bytes | None]:
    """Fetch exact-run bytes; report is not protected producer or deployment approval."""
    blocked = {"status": "unknown", "artifact_provenance_verified": False, "deployment_authorized": False}
    try:
        if (not isinstance(organization, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}", organization)
                or not isinstance(project, str) or not project.strip() or project != project.strip() or project in (".", "..") or len(project) > 128
                or any(c in project for c in "/\\?#%") or any(ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF for c in project)
                or not isinstance(requirement, dict) or set(requirement) != {"build_id", "definition_id", "repository_id", "branch", "revision"}
                or type(requirement["build_id"]) is not int or requirement["build_id"] <= 0
                or type(requirement["definition_id"]) is not int or requirement["definition_id"] <= 0
                or not isinstance(expected_host, str) or not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?", expected_host)
                or "." not in expected_host or ".." in expected_host):
            raise ValueError
        try:
            ipaddress.ip_address(expected_host)
        except ValueError:
            pass
        else:
            raise ValueError
        if ((reviewed_plan is None) != (target is None) or (queue_result is not None and reviewed_plan is None)
                or (reviewed_plan is not None and not _review_matches(reviewed_plan, requirement, organization, project, target, expected_managed))
                or (queue_result is not None and not _queue_result_matches(queue_result, reviewed_plan, requirement))):
            raise ValueError
        observed = build_reader(organization, project, requirement, source_repository=source_repository)
        if not isinstance(observed, dict) or observed.get("status") != "matched-unverified" or observed.get("source_repository_match") != "matched-unverified":
            raise ValueError
        token = token_provider()
        if not isinstance(token, str) or not token or any(c.isspace() for c in token):
            raise ValueError
        base = f"https://dev.azure.com/{quote(organization, safe='')}/{quote(project, safe='')}/_apis/pipelines/{requirement['definition_id']}/runs/{requirement['build_id']}/artifacts"
        url = base + "?" + urlencode({"artifactName": "fabric-source-snapshot", "$expand": "signedContent", "api-version": "7.1"})
        body = metadata_reader(url, token)
        signed = body.get("signedContent") if isinstance(body, dict) else None
        if body.get("name") != "fabric-source-snapshot" or not isinstance(signed, dict):
            raise ValueError
        expires = datetime.fromisoformat(signed.get("signatureExpires", "").replace("Z", "+00:00"))
        current = now if now is not None else datetime.now(timezone.utc)
        if expires.tzinfo is None or current.tzinfo is None or expires <= current:
            raise ValueError
        signed_url = signed.get("url")
        if not isinstance(signed_url, str) or len(signed_url) > 8192:
            raise ValueError
        parsed = urlsplit(signed_url)
        if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port is not None or parsed.fragment or parsed.hostname != expected_host.lower() or not parsed.query:
            raise ValueError
        snapshot, metadata = _unpack(downloader(signed_url))
        result = inspect_provenance(snapshot, metadata, requirement, organization, project, source_repository, expected_managed=expected_managed, build_reader=lambda *args, **kwargs: observed)
        if result.get("status") != "producer-match-artifact-origin-unverified":
            raise ValueError
        if reviewed_plan is not None and not _review_matches(reviewed_plan, requirement, organization, project, target, expected_managed, result["artifact_sha256"]):
            raise ValueError
        report = {"status": "retrieved-unverified", "artifact_sha256": result["artifact_sha256"], "source_revision": result["source_revision"], "queue_review_consistency": "matched-unverified" if reviewed_plan is not None else "not-checked", "artifact_provenance_verified": False, "deployment_authorized": False}
        if reviewed_plan is not None:
            report["queue_review_sha256"] = hashlib.sha256(json.dumps(reviewed_plan, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()
        if queue_result is not None:
            report["queue_result_consistency"] = "matched-unverified"
        return report, snapshot
    except Exception:
        return blocked, None


def main() -> int:
    parser = argparse.ArgumentParser(description="Retrieve one selected source snapshot for review; does not deploy")
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--managed-contract", type=Path, required=True)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--download-host", required=True, help="Explicitly reviewed HTTPS artifact download hostname")
    parser.add_argument("--output", type=Path, required=True, help="New file for the downloaded source snapshot")
    parser.add_argument("--queue-review", type=Path, help="Optional saved source-snapshot queue review to compare")
    parser.add_argument("--queue-result", type=Path, help="Optional non-secret queue result; requires --queue-review")
    args = parser.parse_args()
    if args.queue_result and not args.queue_review:
        parser.error("--queue-result requires --queue-review")
    try:
        paths = (args.contract, args.managed_contract, args.build) + ((args.queue_review,) if args.queue_review else ()) + ((args.queue_result,) if args.queue_result else ())
        if any(path.stat().st_size > 1024 * 1024 for path in paths):
            raise ValueError
        target = strict_loads(args.contract.read_text(encoding="utf-8-sig"))
        managed = strict_loads(args.managed_contract.read_text(encoding="utf-8-sig"))
        build = strict_loads(args.build.read_text(encoding="utf-8-sig"))
        if (validate_contract(target) or validate_managed(managed) or not isinstance(build, dict)
                or build.get("branch") != "refs/heads/" + target["source"]["branch"]
                or build.get("revision") != target["source"]["revision"].lower()
                or target["source"]["branch"] != managed["dev_git"]["branch"]
                or target["source"]["source_root"].replace("\\", "/").strip("/") != managed["source_root"].replace("\\", "/").strip("/")):
            raise ValueError
        deployment = target["deployment"]
        review = strict_loads(args.queue_review.read_text(encoding="utf-8-sig")) if args.queue_review else None
        if args.queue_review is not None and review is None:
            raise ValueError
        queue_result = strict_loads(args.queue_result.read_text(encoding="utf-8-sig")) if args.queue_result else None
        if args.queue_result is not None and queue_result is None:
            raise ValueError
        report, snapshot = fetch(deployment["organization"], deployment["project"], build, managed["dev_git"]["repository"], managed, args.download_host, reviewed_plan=review, target=target if review is not None else None, queue_result=queue_result)
        if report["status"] != "retrieved-unverified" or snapshot is None:
            raise ValueError
        with args.output.open("xb") as stream:
            stream.write(snapshot)
    except (OSError, UnicodeError, ValueError, TypeError, KeyError):
        parser.exit(1, "Cannot retrieve source artifact; check the selected producer, reviewed host and new output path.\n")
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
