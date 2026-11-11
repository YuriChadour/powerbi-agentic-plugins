"""Read selected Azure DevOps resource names; never return credentials or values."""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from uuid import UUID

sys.dont_write_bytecode = True
from azure_devops_environments import _NoRedirect, _token

KINDS = {"service_connection", "variable_group", "agent_pool"}


def _read(url: str, token: str) -> tuple[dict, str | None]:
    parsed = urlsplit(url)
    query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
    suffixes = ("/_apis/serviceendpoint/endpoints", "/_apis/distributedtask/variablegroups", "/_apis/distributedtask/pools")
    if parsed.scheme != "https" or parsed.netloc.lower() != "dev.azure.com" or parsed.fragment or not parsed.path.endswith(suffixes) or set(query) - {"api-version", "continuationToken"} or query.get("api-version") != ["7.1"] or any(len(values) != 1 for values in query.values()):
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
        return body, response.headers.get("x-ms-continuationtoken")


def inspect(organization: object, project: object, requirements: object, *, token_provider=_token, read_page=_read) -> dict:
    if not isinstance(organization, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}", organization) or not isinstance(project, str) or not project.strip() or project != project.strip() or project in (".", "..") or len(project) > 128 or any(char in project for char in "/\\?#%") or any(ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF for char in project):
        return {"status": "invalid", "reason": "Explicit Azure DevOps organization and project names are required"}
    if not isinstance(requirements, list) or not requirements:
        return {"status": "invalid", "reason": "Explicit resource requirements are required"}
    desired, indexes, identities, vaults = {}, [], {}, {}
    for index, requirement in enumerate(requirements, 1):
        if not isinstance(requirement, dict) or not {"kind", "name"}.issubset(requirement) or set(requirement) - {"kind", "name", "tenant_id", "client_id", "vault_name", "secret_name", "service_endpoint_id"} or not isinstance(requirement["kind"], str) or requirement["kind"] not in KINDS or not isinstance(requirement["name"], str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,127}", requirement["name"]):
            return {"status": "invalid", "reason": "Resource requirement is invalid"}
        if ("tenant_id" in requirement) != ("client_id" in requirement) or ("tenant_id" in requirement and requirement["kind"] != "service_connection"):
            return {"status": "invalid", "reason": "Service connection identity requirements are invalid"}
        if "tenant_id" in requirement:
            try:
                tenant, client = UUID(requirement["tenant_id"]), UUID(requirement["client_id"])
                if not tenant.int or not client.int:
                    raise ValueError
            except (ValueError, TypeError, AttributeError):
                return {"status": "invalid", "reason": "Service connection identity requirements are invalid"}
        vault_fields = {"vault_name", "secret_name", "service_endpoint_id"}
        if vault_fields.intersection(requirement) and (not vault_fields.issubset(requirement) or requirement["kind"] != "variable_group"):
            return {"status": "invalid", "reason": "Variable-group Key Vault requirements are invalid"}
        if vault_fields.issubset(requirement):
            try:
                vault_name, secret_name = requirement["vault_name"], requirement["secret_name"]
                endpoint = UUID(requirement["service_endpoint_id"])
                if not isinstance(vault_name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{1,22}[A-Za-z0-9]", vault_name) or not isinstance(secret_name, str) or not re.fullmatch(r"[A-Za-z0-9-]{1,127}", secret_name) or not endpoint.int:
                    raise ValueError
            except (ValueError, TypeError, AttributeError):
                return {"status": "invalid", "reason": "Variable-group Key Vault requirements are invalid"}
        key = (requirement["kind"], requirement["name"].casefold())
        if key in desired:
            return {"status": "invalid", "reason": "Resource requirements contain duplicates"}
        desired[key] = []
        if "tenant_id" in requirement:
            identities[key] = (tenant, client)
        if vault_fields.issubset(requirement):
            vaults[key] = (vault_name.casefold(), secret_name.casefold(), endpoint)
        indexes.append((index, key))
    try:
        token = token_provider()
        if not isinstance(token, str) or not token or any(char.isspace() for char in token):
            raise ValueError
    except Exception:
        return {"status": "unknown", "reason": "Azure DevOps read token is unavailable"}
    org = quote(organization, safe="")
    project_segment = quote(project, safe="")
    paths = {"service_connection": f"{org}/{project_segment}/_apis/serviceendpoint/endpoints", "variable_group": f"{org}/{project_segment}/_apis/distributedtask/variablegroups", "agent_pool": f"{org}/_apis/distributedtask/pools"}
    unavailable = set()
    for kind in sorted({key[0] for key in desired}):
        continuation, seen_tokens, seen_ids = None, set(), set()
        try:
            for _ in range(1000):
                query = {"api-version": "7.1"}
                if continuation is not None:
                    query["continuationToken"] = continuation
                body, continuation = read_page("https://dev.azure.com/" + paths[kind] + "?" + urlencode(query), token)
                if not isinstance(body, dict) or not isinstance(body.get("value"), list):
                    raise ValueError
                for item in body["value"]:
                    if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                        raise ValueError
                    identifier = UUID(item.get("id", "")) if kind == "service_connection" else item.get("id")
                    if kind == "service_connection":
                        if not identifier.int:
                            raise ValueError
                    elif type(identifier) is not int or identifier <= 0:
                        raise ValueError
                    if identifier in seen_ids:
                        raise ValueError
                    seen_ids.add(identifier)
                    key = (kind, item["name"].casefold())
                    if key in desired:
                        ready = item.get("isReady") if kind == "service_connection" else None
                        group_type = item.get("type") if kind == "variable_group" else None
                        linked = True if group_type == "AzureKeyVault" else False if group_type == "Vsts" else None
                        identity_status = "not-requested"
                        if key in identities:
                            identity_status = "unknown"
                            authorization = item.get("authorization")
                            if isinstance(authorization, dict) and authorization.get("scheme") in ("ServicePrincipal", "WorkloadIdentityFederation") and isinstance(authorization.get("parameters"), dict):
                                parameters = authorization["parameters"]
                                keys = [name.casefold() for name in parameters if isinstance(name, str)]
                                if len(keys) == len(parameters) and len(keys) == len(set(keys)):
                                    lowered = {name.casefold(): value for name, value in parameters.items()}
                                    try:
                                        observed = (UUID(lowered["tenantid"]), UUID(lowered["serviceprincipalid"]))
                                        if all(value.int for value in observed):
                                            identity_status = "matched-unverified" if observed == identities[key] else "mismatch"
                                    except (KeyError, ValueError, TypeError, AttributeError):
                                        pass
                        vault_status = "not-requested"
                        if key in vaults:
                            vault_status = "unknown"
                            provider = item.get("providerData")
                            variables = item.get("variables")
                            if item.get("type") != "AzureKeyVault":
                                vault_status = "mismatch" if isinstance(item.get("type"), str) else "unknown"
                            elif isinstance(provider, dict) and isinstance(provider.get("vault"), str) and isinstance(variables, dict) and all(isinstance(name, str) for name in variables) and len({name.casefold() for name in variables}) == len(variables):
                                try:
                                    observed_endpoint = UUID(provider.get("serviceEndpointId", ""))
                                    vault_name, secret_name, expected_endpoint = vaults[key]
                                    names = {name.casefold(): value for name, value in variables.items()}
                                    selected_secret = names.get(secret_name)
                                    if provider["vault"].casefold() != vault_name or observed_endpoint != expected_endpoint or secret_name not in names:
                                        vault_status = "mismatch"
                                    elif isinstance(selected_secret, dict) and (selected_secret.get("enabled") is False or selected_secret.get("isSecret") is False):
                                        vault_status = "mismatch"
                                    elif isinstance(selected_secret, dict) and selected_secret.get("enabled") is True and selected_secret.get("isSecret") is True:
                                        vault_status = "matched-unverified"
                                except (ValueError, TypeError, AttributeError):
                                    pass
                        desired[key].append({"id": str(identifier), "ready": ready if type(ready) is bool else None, "key_vault_linked": linked, "identity_status": identity_status, "vault_status": vault_status})
                if not continuation:
                    break
                if not isinstance(continuation, str) or continuation in seen_tokens or len(continuation) > 2048:
                    raise ValueError
                seen_tokens.add(continuation)
            else:
                raise ValueError
        except Exception:
            unavailable.add(kind)
    results = []
    for index, key in indexes:
        values = desired[key]
        state = "unknown" if key[0] in unavailable else "observed" if len(values) == 1 else "ambiguous" if len(values) > 1 else "not-observed"
        record = {"requirement_index": index, "kind": key[0], "status": state}
        if state == "observed":
            record["resource_id"] = values[0]["id"]
            if key[0] == "service_connection":
                record["service_connection_ready"] = values[0]["ready"] if values[0]["ready"] is not None else "unknown"
                if key in identities:
                    record["identity_status"] = values[0]["identity_status"]
            elif key[0] == "variable_group":
                record["key_vault_linked"] = values[0]["key_vault_linked"] if values[0]["key_vault_linked"] is not None else "unknown"
                if key in vaults:
                    record["key_vault_binding_status"] = values[0]["vault_status"]
        results.append(record)
    return {"status": "observed-partial" if unavailable else "observed", "resources": results, "absence_proven": False, "permissions_and_checks_verified": False}
