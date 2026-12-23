from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = ROOT / "conformance" / "schema" / "fixture.schema.json"
NEG_DIR = ROOT / "conformance" / "fixtures" / "negative"
POS_DIR = ROOT / "conformance" / "fixtures" / "positive"
BUILD_VECTORS = ROOT / "scripts" / "build_vectors.py"

BASE_NOW = 1765584000
DEFAULT_AUD = "https://mcp.example.org/tools/invoke"
DEFAULT_ISS = "https://tda.example.org"

DEFAULT_JWKS = {
    "keys": [
        {
            "kty": "EC",
            "crv": "P-256",
            "x": "AhmfM_C2RDkoJ4-wmZ5pojpPLBUr321s32bIuAKC100",
            "y": "GUp968uXcS0t2jyowqh2W1b0X8dYWZZS8o18ZTBuV5Q",
            "kid": "tda-es256-test-01",
            "alg": "ES256",
            "iss": DEFAULT_ISS,
            "allowed_algs": ["ES256"],
            "max_depth_ceiling": 3,
        }
    ]
}


def make_grant_chain(
    *,
    jti: str = "grant-leaf-01",
    aud: str | list[str] = DEFAULT_AUD,
    iat_offset: int = -60,
    nbf_offset: int | None = -60,
    exp_offset: int = 300,
    parent_hash: str | None = "sha256-parent-root-01",
    allow_redelegation: bool = False,
    scope: str = "tools:invoke",
) -> list[dict[str, Any]]:
    claims: dict[str, Any] = {
        "iss": DEFAULT_ISS,
        "sub": "did:example:agent-leaf-01",
        "aud": aud,
        "jti": jti,
        "iat": BASE_NOW + iat_offset,
        "exp": BASE_NOW + exp_offset,
        "del_depth": 1,
        "max_depth": 3,
        "allow_redelegation": allow_redelegation,
        "scope": scope,
        "cnf": {"jkt": "jkt-es256-test-01"},
    }
    if nbf_offset is not None:
        claims["nbf"] = BASE_NOW + nbf_offset
    if parent_hash is not None:
        claims["parent_hash"] = parent_hash
    return [{"token": f"eyJ0ZXN0.{jti}.sig", "decoded_claims": claims}]


def make_fixture(
    *,
    fixture_id: str,
    slug: str,
    title: str,
    section_ref: str,
    binding: str,
    decision: str,
    http_status: int,
    outcome_class: str,
    reason_code: str | None,
    downstream_invocations: int,
    assertion_status: str,
    coverage_complete: bool,
    offline_mode: bool = False,
    resolved_at_unix: int | None = BASE_NOW - 30,
    refresh_available: bool = True,
    endpoint_reachable: bool = True,
    revoked_jtis: list[str] | None = None,
    grant_chain: list[dict[str, Any]] | None = None,
    jti_state: dict[str, Any] | None = None,
    retry_trace: dict[str, Any] | None = None,
    header_value: str | None = None,
) -> tuple[Path, dict[str, Any]]:
    target_dir = POS_DIR if fixture_id.startswith("POS-") else NEG_DIR
    path = target_dir / f"{fixture_id}-{slug}.json"

    receiver_obs: dict[str, Any] = {
        "protected_receiver_id": DEFAULT_AUD,
        "coverage_complete": coverage_complete,
        "expected_assertion_status": assertion_status,
    }
    if assertion_status == "supported":
        receiver_obs["observation_deadline_unix"] = BASE_NOW + 60
        receiver_obs["arrival_log_digest"] = "sha256:" + ("0" * 64)
    elif assertion_status == "refuted":
        receiver_obs["arrivals_observed_count"] = 1
    elif assertion_status == "unverified":
        receiver_obs["unsuppliable_fields"] = ["receiver_arrival_log"]

    headers: dict[str, str] = {
        "DPoP": "dpop-proof-placeholder",
        "Authorization": "DPoP leaf-token-placeholder",
        "Idempotency-Key": f"req-{fixture_id.lower()}",
        "WIMSE-Delegation-Chain": header_value if header_value is not None else "eyJ0ZXN0X2NoYWluXQ",
    }

    fixture: dict[str, Any] = {
        "id": fixture_id,
        "title": title,
        "section_ref": section_ref,
        "binding": binding,
        "offline_mode": offline_mode,
        "now_unix": BASE_NOW,
        "trust_anchors": {
            "target_audience": DEFAULT_AUD,
            "max_status_age_secs": 300,
            "clock_skew_secs": 30,
            "tda_jwks": DEFAULT_JWKS,
        },
        "status_list": {
            "resolved_at_unix": resolved_at_unix,
            "refresh_available": refresh_available,
            "endpoint_reachable": endpoint_reachable,
            "revoked_jtis": revoked_jtis or [],
        },
        "request": {
            "method": "POST",
            "uri": DEFAULT_AUD,
            "action_id": f"act-{fixture_id.lower()}",
            "headers": headers,
        },
        "grant_chain": grant_chain or make_grant_chain(),
        "expected": {
            "decision": decision,
            "http_status": http_status,
            "outcome_class": outcome_class,
            "reason_code": reason_code,
            "downstream_invocations": downstream_invocations,
            "receiver_observation": receiver_obs,
        },
    }
    if jti_state is not None:
        fixture["jti_state"] = jti_state
    if retry_trace is not None:
        fixture["retry_trace"] = retry_trace

    return path, fixture


def build_all_fixtures() -> list[tuple[Path, dict[str, Any]]]:
    fixtures: list[tuple[Path, dict[str, Any]]] = []

    core_neg: list[tuple[str, str, str, str, str, int, str, str, dict[str, Any]]] = [
        ("NEG-01", "scope-widening-or-dupe", "Scope widen or duplicate entry", "Section 4.2", "DENY", 403, "policy", "scope_widened", {}),
        ("NEG-02", "broken-par-hash", "Broken parent linkage hash", "Section 2.2", "DENY", 403, "policy", "invalid_parent_hash", {}),
        ("NEG-03", "depth-exceeded", "Depth limit exceeded or missing", "Section 2.2", "DENY", 403, "policy", "depth_exceeded", {}),
        ("NEG-04", "redelegation-disallowed", "Redelegation not permitted", "Section 2.2", "DENY", 403, "policy", "redelegation_disallowed", {}),
        ("NEG-05", "audience-mismatch", "Target audience mismatch", "Section 3.1", "DENY", 403, "policy", "invalid_audience", {}),
        ("NEG-06", "invalid-dpop", "Invalid DPoP proof or cnf.jkt binding", "Section 3.3", "DENY", 401, "policy", "invalid_dpop", {}),
        ("NEG-07", "invalid-ath", "DPoP ath claim mismatch", "Section 3.3", "DENY", 401, "policy", "invalid_ath", {}),
        ("NEG-08", "invalid-issuer", "Untrusted issuer or key binding", "Section 3.3", "DENY", 401, "policy", "invalid_issuer", {}),
        ("NEG-09a", "expired-grant", "Expired grant (exp)", "Section 3.2", "DENY", 401, "policy", "token_expired", {"exp_offset": -120}),
        ("NEG-09b", "future-iat", "Future iat beyond clock skew", "Section 3.2", "DENY", 401, "policy", "token_not_yet_valid", {"iat_offset": 120}),
        ("NEG-09c", "future-nbf", "Future nbf beyond clock skew", "Section 3.2", "DENY", 401, "policy", "token_not_yet_valid", {"nbf_offset": 120}),
        ("NEG-09d", "child-predates-parent", "Child pre-dates parent lifetime", "Section 3.2", "DENY", 403, "policy", "validity_widened", {}),
        (
            "NEG-10a",
            "committed-jti-replay",
            "Replay of COMMITTED jti",
            "Section 3.4",
            "DENY",
            403,
            "policy",
            "grant_replayed",
            {"jti_state": {"single_use": True, "prior_entries": [{"jti": "grant-leaf-01", "state": "COMMITTED"}]}},
        ),
        (
            "NEG-10b",
            "inflight-retry",
            "IN_FLIGHT retry holds ambiguous",
            "Section 3.4",
            "HOLD_AMBIGUOUS",
            409,
            "availability",
            "operation_in_flight",
            {"jti_state": {"single_use": True, "prior_entries": [{"jti": "grant-leaf-01", "state": "IN_FLIGHT"}]}},
        ),
        (
            "NEG-10c",
            "reconciliation-unavailable",
            "Unknown pre-dispatch reconciliation unavailable",
            "Section 3.4",
            "FAIL_CLOSED",
            503,
            "availability",
            "reconciliation_unavailable",
            {
                "retry_trace": {
                    "dpop_proof_p1_jti": "dpop-p1",
                    "dpop_proof_p2_jti": "dpop-p2",
                    "p1_replay_http_status": 503,
                    "leaf_state_after_step_1": "IN_FLIGHT",
                    "retry_before_exp": True,
                    "leaf_state_after_step_2": "IN_FLIGHT",
                    "max_downstream_dispatches_on_retry": 0,
                    "resume_policy_denial_mutates_state": False,
                }
            },
        ),
        ("NEG-10d", "action-conflict", "Changed operation fingerprint for action_id", "Section 3.4", "DENY", 409, "policy", "action_conflict", {}),
        (
            "NEG-10e",
            "aborted-reauth-required",
            "Confirmed ABORTED grant requires re-auth",
            "Section 3.4",
            "DENY",
            403,
            "policy",
            "reauth_required",
            {"jti_state": {"single_use": True, "prior_entries": [{"jti": "grant-leaf-01", "state": "ABORTED"}]}},
        ),
        ("NEG-11", "revoked-chain-token", "Revoked token in delegation chain", "Section 3.5", "DENY", 401, "policy", "revoked", {"revoked_jtis": ["grant-leaf-01"]}),
        ("NEG-12a", "revocation-stale", "Stale or malformed revocation status list", "Section 3.5", "FAIL_CLOSED", 503, "availability", "revocation_stale", {"resolved_at_unix": BASE_NOW - 301, "refresh_available": False}),
        (
            "NEG-12b",
            "revocation-unreachable",
            "Stale status plus unreachable endpoint",
            "Section 3.5",
            "FAIL_CLOSED",
            503,
            "availability",
            "revocation_unreachable",
            {"resolved_at_unix": BASE_NOW - 301, "refresh_available": False, "endpoint_reachable": False},
        ),
        ("NEG-13", "unenforceable-constraint", "Unenforceable aggregate constraint", "Section 3.2", "FAIL_CLOSED", 503, "could_not_verify", "unenforceable_constraint", {"offline_mode": True}),
        ("NEG-15", "empty-chain", "Empty WIMSE-Delegation-Chain array", "Section 2.3", "DENY", 400, "policy", "invalid_delegation_chain", {"header_value": "W10"}),
        ("NEG-16", "duplicate-header", "Duplicate WIMSE-Delegation-Chain header", "Section 2.3", "DENY", 400, "policy", "invalid_delegation_chain", {}),
        ("NEG-17", "bad-encoding-or-dup-key", "Invalid base64url or duplicate JWS JSON key", "Section 2.3", "DENY", 400, "policy", "invalid_delegation_chain", {}),
        ("NEG-18", "header-too-large", "Header exceeds 16,384 byte limit", "Section 2.3", "FAIL_CLOSED", 431, "policy", "header_too_large", {"header_value": "A" * 16385}),
        ("NEG-19", "unsupported-asor-detail", "Invalid or unsupported asor-04 detail", "Section 2.2", "DENY", 400, "policy", "unsupported_authorization_detail", {}),
        ("NEG-20", "unsafe-path-translation", "Unsafe path_prefix translation", "Section 2.2", "DENY", 403, "policy", "unsafe_constraint_translation", {}),
        ("NEG-21", "unknown-detail-type", "Unknown authorization_details type", "Section 2.2", "DENY", 400, "policy", "unsupported_authorization_detail", {}),
        ("NEG-22a", "missing-leaf-scope", "Missing required leaf scope", "Section 3.2.1", "DENY", 403, "policy", "action_unauthorized", {}),
        ("NEG-22b", "path-outside-prefix", "Request path outside path_prefix", "Section 3.2.1", "DENY", 403, "policy", "action_unauthorized", {}),
        ("NEG-22c", "amount-exceeds-max", "Amount exceeds max_amount constraint", "Section 3.2.1", "DENY", 403, "policy", "action_unauthorized", {}),
        ("NEG-22d", "resource-not-allowed", "Target resource not in allowed_resources", "Section 3.2.1", "DENY", 403, "policy", "action_unauthorized", {}),
    ]

    for fid, slug, title, sec, decision, status, outcome_class, reason_code, opts in core_neg:
        fixtures.append(
            make_fixture(
                fixture_id=fid,
                slug=slug,
                title=title,
                section_ref=sec,
                binding="mcp-http",
                decision=decision,
                http_status=status,
                outcome_class=outcome_class,
                reason_code=reason_code,
                downstream_invocations=0,
                assertion_status="unverified",
                coverage_complete=False,
                offline_mode=opts.get("offline_mode", False),
                resolved_at_unix=opts.get("resolved_at_unix", BASE_NOW - 30),
                refresh_available=opts.get("refresh_available", True),
                endpoint_reachable=opts.get("endpoint_reachable", True),
                revoked_jtis=opts.get("revoked_jtis"),
                grant_chain=make_grant_chain(
                    iat_offset=opts.get("iat_offset", -60),
                    nbf_offset=opts.get("nbf_offset", -60),
                    exp_offset=opts.get("exp_offset", 300),
                ),
                jti_state=opts.get("jti_state"),
                retry_trace=opts.get("retry_trace"),
                header_value=opts.get("header_value"),
            )
        )

    pos_specs = [
        ("POS-01", "valid-delegation-chain", "Valid single- or multi-hop attenuated chain", "mcp-http"),
        ("POS-02", "single-use-commit", "Fresh jti transitions IN_FLIGHT -> COMMITTED once", "mcp-http"),
        ("POS-03", "lost-response-recovery", "Reconciliation settles action to COMMITTED with cached receipt", "a2a-http"),
        ("POS-04", "fresh-status-window", "Status age strictly within [0, max_status_age)", "mcp-http"),
        ("POS-05", "clock-skew-boundary", "Timestamp within tolerated clock skew window", "mcp-http"),
        ("POS-06", "leaf-action-authorized", "Request satisfies leaf scopes, path_prefix, amount, and resource", "generic-http"),
    ]
    for fid, slug, title, binding in pos_specs:
        fixtures.append(
            make_fixture(
                fixture_id=fid,
                slug=slug,
                title=title,
                section_ref="Section 5.1",
                binding=binding,
                decision="ALLOW",
                http_status=200,
                outcome_class="allow",
                reason_code=None,
                downstream_invocations=1,
                assertion_status="supported",
                coverage_complete=True,
            )
        )

    return fixtures


def validate_fixtures(fixtures: list[tuple[Path, dict[str, Any]]], strict: bool) -> None:
    try:
        from jsonschema import Draft202012Validator
    except ImportError:
        print("Skipping jsonschema validation (jsonschema not installed).")
        return

    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)

    errors: list[str] = []
    for path, instance in fixtures:
        for err in sorted(validator.iter_errors(instance), key=str):
            loc = "/".join(str(p) for p in err.absolute_path) or "<root>"
            errors.append(f"{path.name} [{loc}]: {err.message}")
    if errors:
        msg = "Schema validation findings:\n" + "\n".join(errors)
        if strict:
            raise RuntimeError(msg)
        print(msg)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate -01 draft conformance fixtures.")
    parser.add_argument("--clean", action="store_true", help="Remove existing *.json in negative/positive first.")
    parser.add_argument("--strict-schema", action="store_true", help="Fail if any fixture violates fixture.schema.json.")
    parser.add_argument("--no-vectors", action="store_true", help="Skip running scripts/build_vectors.py.")
    args = parser.parse_args()

    NEG_DIR.mkdir(parents=True, exist_ok=True)
    POS_DIR.mkdir(parents=True, exist_ok=True)

    if args.clean:
        for folder in (NEG_DIR, POS_DIR):
            for existing in folder.glob("*.json"):
                existing.unlink()

    fixtures = build_all_fixtures()
    validate_fixtures(fixtures, strict=args.strict_schema)

    for path, payload in fixtures:
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    print(f"Wrote {len(fixtures)} fixtures (excluding NEG-14) to {NEG_DIR.parent}")

    if not args.no_vectors and BUILD_VECTORS.exists():
        subprocess.run([sys.executable, str(BUILD_VECTORS)], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())