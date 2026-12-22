Internet Engineering Task Force: T. Ezell, M. Sergeev
Internet-Draft: Ezell Applied Intelligence
Intended status: Informational
Expires: June 15, 2027
Date: December 2026

# Interoperability Profile for Cross-Runtime Agentic Delegation and Execution Provenance

## draft-ezell-wimse-delegation-interop-profile-01

# Abstract

Autonomous and semi-autonomous AI agent workflows increasingly span multiple execution runtimes, tool servers, and trust boundaries. Delegation across these hops introduces security and operational hazards when identity, scope attenuation, proof-of-possession, replay protection, revocation state, and execution provenance are enforced inconsistently or interpreted differently by inline policy gates and downstream audit systems.
This document defines a concrete, deterministic HTTP and JSON interoperability profile for cross-runtime agentic delegation and execution provenance over Workload Identity in Multi-System Environments (WIMSE) and OAuth 2.0 / DPoP mechanisms. It establishes canonical claim and header conventions, fail-closed verification rules, single-use grant lifecycle state handling (including lost-response retry ambiguity), structured audit record correlation, and a baseline conformance test matrix.

# Status of This Memo

This Internet-Draft is submitted in full conformance with the provisions of BCP 78 and BCP 79.
Internet-Drafts are working documents of the Internet Engineering Task Force (IETF). Note that other groups may also distribute working documents as Internet-Drafts. The list of current Internet-Drafts is at <https://datatracker.ietf.org/drafts/current/>.
Internet-Drafts are draft documents valid for a maximum of six months and may be updated, replaced, or obsoleted by other documents at any time. It is inappropriate to use Internet-Drafts as reference material or to cite them other than as "work in progress."
This Internet-Draft will expire on June 15, 2027.

# Copyright Notice

Copyright (c) 2026 IETF Trust and the persons identified as the document authors. All rights reserved.
This document is subject to BCP 78 and the IETF Trust's Legal Provisions Relating to IETF Documents (<https://trustee.ietf.org/license-info>) in effect on the date of publication of this document. Please review these documents carefully, as they describe your rights and restrictions with respect to this document.

# Table of Contents

* 1. Introduction

* 1.1. Problem Statement

* 1.2. Scope and Non-Goals

* 1.3. Terminology and Conventions

* 2. Architectural Model

* 2.1. Trust Domains and Roles

* 2.2. Canonical Delegation Chain Representation and Claim Mapping

* 2.3. Wire Format and HTTP Header Binding (`WIMSE-Delegation-Chain`)

* 3. Interoperability Profile Requirements

* 3.1. Audience and Binding Enforcement

* 3.2. Monotonic Attenuation and Redelegation Bounds

* 3.3. Proof-of-Possession Binding and Trust Anchors

* 3.4. Single-Use Grant Lifecycle and State Machine

* 3.5. Freshness and Revocation Propagation

* 4. Execution Provenance and Audit Correlation

* 5. Conformance Matrix

* 5.1. Positive Conformance Cases

* 5.2. Negative and Edge-Case Conformance Matrix

* 5.2.1. Recomputable `receiver_observation` Evidence Bundle

* 6. Security Considerations

* 7. IANA Considerations

* 8. References

* 8.1. Normative References

* 8.2. Informative References

* Appendix A. Changes from -00 to -01

* Appendix B. Implementation Status

* Acknowledgements

* Author's Address

# 1. Introduction

Multi-agent and tool-augmented systems increasingly delegate tasks across heterogeneous runtimes: an orchestrator invokes a specialized sub-agent, which calls a Model Context Protocol (MCP) server or Agent-to-Agent (A2A) endpoint, which in turn accesses downstream APIs, databases, or industrial control gateways. Unlike single-hop human-initiated web sessions, delegated agent chains multiply the surface for confused-deputy escalation, replay, stale revocation, and ambiguous execution outcomes.

## 1.1. Problem Statement

Existing identity and authorization specifications establish core building blocks for workload identity, OAuth token exchange, and sender-constrained tokens, yet deployers face interoperability gaps when combining them across runtimes:

* Scope and capability attenuation is frequently checked ad hoc or omitted on intermediate hops.

* Signer identity (the entity that minted or forwarded a token) is conflated with holder identity (the runtime authorized to exercise it). While step 7 of `draft-asor-wimse-agent-delegation-chain-04` specifies fail-closed verification rules for delegation chain validation (and step 8 specifies action authorization rather than only wire-level syntax), cross-runtime deployments still require a single deterministic profile mapping those rules onto HTTP status codes, Problem Details error types, and revocation freshness bounds.

* Single-use grant enforcement often treats every repeat presentation identically, failing to distinguish a malicious or erroneous replay of a committed grant from a retry occurring while an earlier worker's response was lost or is still in flight.

* Inline policy decision points and downstream audit logs lack a shared, cryptographically verifiable correlation identifier tying each grant chain hop to its actual execution outcome.

## 1.2. Scope and Non-Goals

This profile specifies normative interoperability requirements for delegation tokens, proof-of-possession binding, single-use grant state transitions, error signaling, and audit correlation across HTTP and JSON-RPC/MCP transports.
This document does not define a new cryptographic cipher suite, replace OAuth 2.0 or DPoP, or mandate a specific ledger or storage engine.

## 1.3. Terminology and Conventions

The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD", "SHOULD NOT", "RECOMMENDED", "NOT RECOMMENDED", "MAY", and "OPTIONAL" in this document are to be interpreted as described in BCP 14 [RFC2119] [RFC8174] when, and only when, they appear in all capitals, as shown here.
Additional terms used in this specification:

* **Delegation Grant**: A signed assertion or token conveying delegated authority from a principal or upstream workload to a downstream workload subject to attenuation and lifetime bounds.

* **Trust Domain Authority (TDA)**: The authority issuing or anchoring workload identities and delegation trust roots within a trust domain.

* **Policy Enforcement Point (PEP)**: An inline gate (such as an API gateway, MCP proxy, or tool server guard) that validates a delegation chain and request binding prior to execution.

* **Grant Identifier (`jti`)**: A unique identifier for a grant token or assertion used for tracking, revocation, and single-use enforcement.

# 2. Architectural Model

## 2.1. Trust Domains and Roles

A cross-runtime delegation flow involves:

* **Initiator / Principal Context**: The human user, policy engine, or root workload originating the task.

* **Delegating and Receiving Runtimes**: Intermediate agents or services that verify incoming grants, optionally attenuate authority, bind proof-of-possession, and forward requests.

* **Target Resource / Tool Server**: The endpoint executing the requested operation after PEP verification.

* **Audit / Provenance Collector**: A downstream sink recording grant chain metadata, PEP decisions, and execution outcomes.

**Trust-Plane / Enforcement-Plane Split:** This profile operates within the enforcement plane and assumes trust-plane establishment (issuer discovery, key distribution, and authoritative resolution) is handled prior to or alongside inline verification. See Sections 10.1.1, 10.5, 10.7, 10.9, and 10.10 of [I-D.tanase-ain-authoritative-resolution] for related discussion of separating authoritative trust-plane resolution from runtime policy enforcement.

## 2.2. Canonical Delegation Chain Representation and Claim Mapping

To align cleanly with `draft-asor-wimse-agent-delegation-chain-04`, each delegation token (`DT_i`) separates the invariant principal from the acting workload at each hop:

* **Principal Subject (`sub`)**: Invariant identifier of the originating principal across the entire chain. Derived tokens MUST satisfy byte-for-byte equality (`DT_i.sub == DT_0.sub`). In the root token (`DT_0`), `DT_0.sub` MAY use a chain-scoped principal reference resolvable only by the `DT_0` issuer [I-D.molas-agent-principal-refs].

* **Acting Workload (`client_id`)**: Identifier of the specific agent or workload authorized to exercise `DT_i` at hop `i`.

* **Issuer (`iss`)**: Authority that minted and signed `DT_i`.

* **Grant Identifier (`jti`) & Validity Window (`iat`, `nbf`, `exp`)**: Unique identifier and Unix epoch validity bounds for `DT_i`.

* **Parent Linkage (`par_hash`)**: Cryptographic digest (`sha256` over the serialized parent token) binding child token `DT_i` (`i > 0`) to `DT_{i-1}`. This profile adopts `par_hash` (matching `draft-asor-wimse-agent-delegation-chain-04`); legacy references to `parent_hash` in earlier revisions map 1:1 to `par_hash`.

* **Delegation Constraints**: Remaining hop depth (`max_depth`) and redelegation flag (`allow_redelegation`).

* **Structured Authority (`authorization_details`)**: Array of `{type, scopes, constraints}` objects evaluated under Section 3.2.

## 2.3. Wire Format and HTTP Header Binding (`WIMSE-Delegation-Chain`)

Implementations transporting a delegation chain over HTTP or MCP Streamable HTTP MUST encode the chain in the `WIMSE-Delegation-Chain` HTTP header field as a UTF-8 JSON array serialized and encoded using unpadded `base64url` ([RFC4648], Section 5).

* **Ordering:** Element `0` MUST be the root delegation token (`DT_0`), and each subsequent element `i` (`1 <= i < n`) MUST be a child token directly derived from element `i - 1`. The final element (`DT_{n-1}`) MUST be the leaf token bound to the current request's proof-of-possession key (`cnf.jkt`).

* **Encoding & Canonicalization:** Intermediaries MUST forward the exact `base64url` header string received from upstream without re-encoding or reordering elements, so parent hash (`par_hash`) verification remains deterministic across hops.

* **Validation Order:** A PEP receiving a request MUST execute checks in this order:

  1. Parse `WIMSE-Delegation-Chain` and enforce the header sizing budget (Section 3.3).

  2. Verify DPoP proof signature, `htm`, `htu`, `ath`, and leaf `cnf.jkt` binding (Section 3.3).

  3. Verify chain continuity (`par_hash` linkage, `iat`/`nbf`/`exp`, `aud`, `max_depth`, `allow_redelegation`, and monotonic `authorization_details` attenuation).

  4. Verify revocation status freshness (Section 3.5).

  5. Evaluate single-use grant lifecycle state (Section 3.4).

### Example Request

```
POST /mcp/tools/write HTTP/1.1
Host: mcp.example.org
Content-Type: application/json
Authorization: DPoP <leaf-grant-token>
DPoP: <dpop-proof-jwt>
WIMSE-Delegation-Chain: <base64url-encoded JSON array [DT_0, DT_1]>
Idempotency-Key: req-9f8e7d6c

{"action_id":"act-001","params":{"path":"org/project-alpha/docs"}}

```

### Example Error Response (RFC 9457 Problem Details)

```
HTTP/1.1 403 Forbidden
Content-Type: application/problem+json

{
  "type": "urn:ietf:params:wimse:error:scope-widened",
  "title": "Monotonic Attenuation Violation",
  "status": 403,
  "detail": "Child token requests scope beyond parent grant bounds.",
  "reason_code": "scope_widened",
  "outcome_class": "policy",
  "correlation_id": "corr-1234abcd"
}

```

# 3. Interoperability Profile Requirements

## 3.1. Audience and Binding Enforcement

A PEP MUST verify that the target resource server is an intended audience (`aud`) of the presented grant and MUST fail closed with HTTP 403 Forbidden if audience validation fails.

## 3.2. Monotonic Attenuation and Redelegation Bounds

When a child grant is derived from a parent grant:

* The child's permitted `authorization_details` (`type`, `scopes`, `constraints`) MUST be a strict or equal subset of the parent's permitted authority (monotonic attenuation). Widening scope or adding ungranted capabilities MUST be rejected with HTTP 403 Forbidden.

* **Deterministic Subset Comparison Rules:** A child's `authorization_details` array is a valid attenuation of its parent's array if and only if every object `C` in the child matches at least one object `P` in the parent such that:

  * `C.type == P.type` (exact string match).

  * `C.scopes` is a subset of `P.scopes` (exact string set inclusion).

  * For every constraint key `k` present in `P.constraints`, `k` MUST be present in `C.constraints` and its value MUST be equal to or strictly narrower than `P.constraints[k]` (for numeric upper bounds, `C <= P`; for allowed string sets, `C` is a subset of `P`; for path prefixes, `C` shares `P` as a prefix boundary). Unknown constraint keys in `C` not authorized by `P` MUST be rejected with HTTP 403 Forbidden (`scope_widened`).

* If the parent grant sets `allow_redelegation` to false, any derived child grant MUST be rejected with HTTP 403 Forbidden.

* The delegation chain length MUST NOT exceed the permitted `max_depth` bound; violations MUST be rejected with HTTP 403 Forbidden. This profile's depth rule is intentionally stricter than step 3 of `draft-asor-wimse-agent-delegation-chain-04` to ensure deterministic hop-limit enforcement across heterogeneous runtimes.

* The PEP MUST distinguish the grant signer/issuer from the proof-of-possession holder bound to the current request.

* If an offline or stateless PEP receives a delegation chain carrying an aggregate constraint (such as `max_subtree`) that it cannot enforce without shared accounting (or coordinated allocation as described in Section 9.4 of `draft-asor-wimse-agent-delegation-chain-04`), it MUST NOT silently ignore the constraint or allow execution; it MUST fail closed with HTTP 503 Service Unavailable and Problem Details type `urn:ietf:params:wimse:error:unenforceable-constraint` (NEG-13).

## 3.3. Proof-of-Possession Binding and Trust Anchors

Where DPoP [RFC9449] or equivalent sender-constrained proof is required, the PEP MUST verify the proof signature, freshness, HTTP method and URI binding, access/grant token hash (`ath`) binding, and confirmation key thumbprint (`cnf.jkt`). As a profile constraint for trust anchor and policy mapping, implementations MUST enforce key separation and per-issuer key registration so each hop's signing key is explicitly bound to its registered issuer; any later-token verification gap beyond the registered trust roots is tracked explicitly as an open boundary alongside Section 6.4 of `draft-asor-wimse-agent-delegation-chain-04`.

For MCP Streamable HTTP transports conforming to MCP Revision 2026-07-28 [MCP], protected endpoints MUST advertise RFC 9728 Protected Resource Metadata [RFC9728], including `dpop_signing_alg_values_supported` (including `ES256`) and `dpop_bound_access_tokens_required`. On failure, HTTP 401 Unauthorized challenges MUST include `resource_metadata` and `algs` attributes in the `WWW-Authenticate: DPoP` header. General failure MUST result in HTTP 401 Unauthorized.

**Header Sizing Budget (`WIMSE-Delegation-Chain`):** To prevent silent proxy drops across reverse proxies and MCP Streamable HTTP gateways, the serialized `WIMSE-Delegation-Chain` header SHOULD remain within an operational envelope of 8-16 KB. If a presented chain exceeds the receiver's configured header limit, the PEP SHOULD fail closed with HTTP 431 Request Header Fields Too Large rather than truncating the chain or dropping headers.

## 3.4. Single-Use Grant Lifecycle and State Machine

When a grant is designated as single-use, the PEP or target resource server MUST decouple grant redemption from side-effect tracking using three correlated identifiers:

* **`jti`**: Uniquely identifies the single-use grant token (redemption scope).

* **`action_id`**: Uniquely identifies the logical side effect (idempotency scope). Two requests represent the same action if and only if they carry the same authenticated `(sub, action_id)` tuple.

* **`request_id`**: Transport-level attempt identifier (e.g., `Idempotency-Key` header) distinguishing retries of the same call from new attempts.

### Persisted States (Three-State Machine)

Each `(jti, action_id)` record persists in exactly one of three atomic states. (`AMBIGUOUS` is **not** a persisted state; it is an observable reconciliation condition returned while a record remains unresolved in `IN_FLIGHT`.)

| Current State | Event / Trigger | Next State | Downstream Dispatch | HTTP / Error Type | 
| ----- | ----- | ----- | ----- | ----- | 
| *(none)* | First valid presentation of fresh `(jti, action_id, request_id)` | `IN_FLIGHT` | Dispatch once (after atomic write) | Proceed to downstream | 
| `IN_FLIGHT` | Retry with same `request_id` (response lost or still running) | `IN_FLIGHT` | None | `409 Conflict` / `operation-in-flight` | 
| `IN_FLIGHT` | New `request_id` for same `action_id` | `IN_FLIGHT` | None | `409 Conflict` / `action-in-flight` | 
| `IN_FLIGHT` | Provider confirms execution or lease expires with confirmed outcome | `COMMITTED` | None | Record receipt digest; return cached result on authorized recovery | 
| `IN_FLIGHT` | Provider authoritatively confirms non-execution before dispatch | `ABORTED` | None | `403 Forbidden` / `reauth_required` (new grant required) | 
| `IN_FLIGHT` | Provider cannot confirm outcome (reconciliation unavailable) | `IN_FLIGHT` | None | `503 Service Unavailable` + `Retry-After` (`AMBIGUOUS` outcome) | 
| `COMMITTED` | Authorized recovery by same holder (`cnf.jkt`) and `request_id` | `COMMITTED` | None | `200 OK` with cached outcome receipt | 
| `COMMITTED` | Replay outside authorized recovery context or non-replayable op | `COMMITTED` | None | `403 Forbidden` / `grant-replayed` | 
| `ABORTED` | Any subsequent presentation of the same `jti` | `ABORTED` | None | `403 Forbidden` / `reauth_required` | 

**Authorization for Cached Result Retrieval:** A caller MAY retrieve a cached `COMMITTED` outcome receipt only when the request presents a valid proof-of-possession matching the original `cnf.jkt`, the same `action_id`, and the original `request_id`. Any mismatch MUST fail closed with HTTP 403 Forbidden (`grant-replayed`).

**Ambiguous-Outcome Retry Distinction:**

Distributed workflows can lose a worker's response after a side effect is committed, drop connectivity while downstream execution is in progress, or halt before the provider call is dispatched. Implementations MUST differentiate between request-level ambiguity and action-level ambiguity and handle both post-call and pre-call uncertainty recovery scenarios:

* **Confirmed Replay (NEG-10a)**: If the `jti` is already in the `COMMITTED` state and the request is a replay outside an authorized recovery context (or targets a non-replayable operation), the PEP MUST reject the request fail-closed with HTTP 403 Forbidden and Problem Details type `urn:ietf:params:wimse:error:grant-replayed`.

* **Post-Dispatch Lost-Response Uncertainty (NEG-10b)**: When a worker's response is lost or dropped after invoking the downstream provider (or before the gate records the outcome), subsequent presentations MUST NOT re-execute the side effect. Retries presenting the original request/operation ID MUST receive HTTP 409 Conflict (or HTTP 503 Service Unavailable with a `Retry-After` header) and Problem Details type `urn:ietf:params:wimse:error:operation-in-flight`. Retries for the same single-use action under a new or alternative request ID MUST receive HTTP 409 Conflict (or HTTP 503 Service Unavailable with a `Retry-After` header) and Problem Details type `urn:ietf:params:wimse:error:action-in-flight`.

* **Pre-Dispatch Uncertainty and Provider Reconciliation (NEG-10c)**: When a worker halts or fails prior to or during dispatch, the gate MUST perform provider reconciliation according to the following deterministic rules:

  * If the downstream provider confirms acceptance or execution, the gate MUST transition the action to `COMMITTED` and subsequent recovery checks MUST observe the settled outcome without duplicating the action.

  * If the worker stopped prior to invoking the provider and the provider authoritatively confirms non-execution, the gate MUST transition the action to `ABORTED` and MUST require fresh approval and a new grant rather than allowing re-use of the single-use grant without re-authorization (returning HTTP 403 Forbidden).

  * If the downstream provider cannot confirm whether execution occurred, the action record MUST remain in `IN_FLIGHT` (reporting the `AMBIGUOUS` reconciliation condition) returning HTTP 409 Conflict or HTTP 503 Service Unavailable with a `Retry-After` header rather than guessing or prematurely aborting.

## 3.5. Freshness and Revocation Propagation

A PEP MUST reject expired grants (`exp` past current time within configured skew) with HTTP 401 Unauthorized.
When a current, authoritative status assertion establishes revocation of ANY token in the presented chain (root, intermediate, or leaf, including after a successful refresh of an expired cache entry), the PEP MUST deny the request with HTTP 401 Unauthorized, include a DPoP `invalid_token` challenge [RFC9449], record `outcome_class = policy` and `reason_code = revoked`, and MUST NOT disclose which hop in the chain was revoked.

To align with Section 6.5 of `draft-asor-wimse-agent-delegation-chain-04`, revocation status freshness MUST follow these rules:

* `max_status_age` MUST be anchored explicitly to the status list's `iat` (issued-at) timestamp.

* A status assertion is strictly fresh only when `age < max_status_age`, i.e., within the half-open interval `[0, max_status_age)`. When `age == max_status_age` (for example, age `300` against `max_status_age = 300`), the status assertion MUST be treated as unusable/stale.

* **Relationship between `exp` and `max_status_age` (Both Limits Apply):** When `exp` is present on the status list, **both** `current_time < exp` and `age < max_status_age` MUST hold for the status assertion to be usable. An `exp` value in the future MUST NOT extend freshness beyond the PEP's configured `max_status_age` upper bound; the effective validity cutoff is `min(exp, iat + max_status_age)`.

* **Future `iat`, Missing, and Malformed Status Data:** If the status list's `iat` is in the future beyond the PEP's configured `clock_skew_secs`, if `iat` is missing, or if the status artifact is malformed or contains conflicting/unmapped status values, the PEP MUST treat the status assertion as unusable and fail closed with HTTP 503 Service Unavailable (`outcome_class = availability`, `reason_code = status_unknown`).

* If the verifier cannot establish a usable age or refresh the status, it MUST fail closed with HTTP 503 Service Unavailable (`outcome_class = availability`), distinguishing `reason_code = revocation_stale` (expired/stale cache), `reason_code = revocation_unreachable` (refresh required against an unreachable status endpoint), and `reason_code = status_unknown` (future `iat`, missing/malformed status data, status list conflicts, or unmapped values).

# 4. Execution Provenance and Audit Correlation

Every PEP decision (allow, deny, hold, or fail-closed) and subsequent execution outcome SHOULD emit a structured audit record containing the chain `jti` values, `par_hash` links, holder `cnf.jkt`, PEP decision reason, and an outcome correlation identifier so downstream auditors can reconstruct exact authority and side-effect history. Keeping correlation identifiers outside the core delegation token draft and binding each token's `jti` and `par_hash` to the gate decision in this profile aligns with the record layout in Section 4.7 of `draft-gilda-audit-agent-audit-record`. Gate Decision Records MUST distinguish `outcome_class = could_not_verify` (`reason_code = unenforceable_constraint`) from policy denials (`outcome_class = policy`) and infrastructure outages (`outcome_class = availability`), ensuring audit systems clearly differentiate "denied because invalid" from "denied because unchecked."

**Receipt Schema Alignment (`nti-spec` / `INCONCLUSIVE`):** When emitting or validating conformance receipts using the `nti-spec` JSON schema in `conformance/schema/` (including canonicalization hardening), implementations SHOULD align gate-decision and receiver-observation ambiguity states with the schema's fail-closed `INCONCLUSIVE` verdict: `outcome_class = could_not_verify`, unresolved `availability` errors (`revocation_stale`, `revocation_unreachable`, `status_unknown`), and `receiver_observation` `outcome = unverified` MUST NOT be promoted to pass/allow verdicts.

# 5. Conformance Matrix

## 5.1. Positive Conformance Cases

Implementations SHOULD pass valid baseline flows:

* **POS-01**: Valid single-hop or multi-hop attenuated grant chain with matching `aud`, valid `par_hash` chain, within `max_depth`, and valid DPoP proof succeeds and emits correlated audit event.

* **POS-02**: Single-use grant with a fresh `jti` transitions `IN_FLIGHT -> COMMITTED` once and executes the target operation once.

* **POS-03**: Post-dispatch lost-response recovery resolves via provider reconciliation, settling the action to `COMMITTED` with zero duplicate side effects and returning the cached execution receipt. Implementations MUST enforce the signed-answer binding control and `DT_0` `client_id` seed alignment so reconciled responses remain cryptographically bound to the original request and root grant.

* **POS-04**: Cached status resolution strictly within `[0, max_status_age)` (e.g., `299s` for `max_status_age = 300`, anchored to status list `iat`) remains eligible and succeeds without triggering stale-status fail-closed handling.

## 5.2. Negative and Edge-Case Conformance Matrix

Conformant PEPs MUST handle the following cases deterministically.

**Receiver Observation Rule:** For zero-arrival assertions on denied requests, the test harness MUST identify the protected ingress, bind every delivery attempt across all applicable paths (direct and retry) from before submission through a justified delivery/retry deadline, and SHOULD verify visibility with a separate positive control. One matching arrival refutes zero arrivals even if another path has a gap or if a reviewer observes an unattributed record first (for example, one confirmed `C1` arrival refutes a zero-`C1`-arrival claim). If no arrival is observed on the target claim and path coverage cannot be established (for example, seeing only a `C2` arrival with incomplete coverage leaves `C1` unverified), the harness MUST report the assertion as `unverified` and MUST NOT award a pass.

### 5.2.1. Recomputable `receiver_observation` Evidence Bundle

To ensure objective verification and prevent ambiguous assertions, the receiver observation evidence bundle MUST be recomputable and supply the following structured fields:

* `protected_receiver_id`: Target service URI or receiver identity.

* `in_scope_paths`: Each ingress, retry, and store-and-forward path, mapping `required_paths` against `observed_paths`, including a boolean `coverage_complete` flag.

* `denied_at` / `denied_at_unix`: Receiver-side denial timestamp, stating clock source and clock skew bounds.

* `denial_reason_code` / `reason_code`: Receiver-side gate or denial reason code; unknown codes MUST NOT be coerced into a known denial reason.

* `observation_deadline` / `observation_deadline_unix`: Defined observation deadline along with its clock source.

* `arrival_log_digest`: Cryptographic digest of the arrival log, explicitly specifying the digest algorithm and canonicalization rules. A digest proves the integrity of recorded entries, not the completeness of the arrival log, which MUST be established separately.

* `outcome`: An enum with three distinct states:

  * `refuted`: One or more attributable arrivals observed on any in-scope path.

  * `supported`: Zero attributable arrivals across all in-scope paths through `observation_deadline_unix` with `coverage_complete: true`.

  * `unverified`: Zero observed arrivals on covered paths, but coverage is incomplete (one or more in-scope paths omitted, missing deadline, or unobserved before the deadline). Partial coverage MUST NOT be reported or upgraded to `supported`.

**Non-WIMSE Gap Mapping Note (ASIN-HHC Caveat, NEG-14):** ASIN-HHC is not a WIMSE implementation and claims no WIMSE conformance or interoperability. In the worked example `NEG-14` (QUEST-004 claim #2 settlement, ASIN-HHC ledger seq 807), the mapped `receiver_observation` sub-schema validates with 0 errors (`protected_receiver_id`, `coverage_complete: false`, `non_wimse_source: true`, `arrivals_observed_count: 1`, `unsuppliable_fields: [denied_at_unix, reason_code, observation_deadline_unix, arrival_log_digest]`) and grades honestly as `unverified` (not `refuted`, and not `supported` due to incomplete path coverage `observed_paths [direct]` vs. `required_paths [direct, retry]`). Three residual full-fixture schema errors remain intentionally documented rather than suppressed or backfilled because the source system is non-WIMSE:

* `grant_chain` (`minItems: 1`): No WIMSE grant chain exists in the source system.

* `trust_anchors.max_status_age_secs` (`null`): No revocation status artifacts exist in the source system.

* `trust_anchors.clock_skew_secs` (`null`): No token validity windows exist in the source system.

Note on `arrival_log_digest`: in `NEG-14`, the field retains the sender-side ledger digest labeled wrong-vantage and is counted in `unsuppliable_fields` for grading because a receiver-vantage arrival log digest does not exist in the record.

| Case ID | Condition | Outcome | Reason Code | HTTP | 
| ----- | ----- | ----- | ----- | ----- | 
| NEG-01 | Non-monotonic scope/capability widen | DENY | `scope_widened` | 403 | 
| NEG-02 | Broken `par_hash` chain link | DENY | `invalid_parent_hash` | 403 | 
| NEG-03 | Hop depth exceeds `max_depth` | DENY | `depth_exceeded` | 403 | 
| NEG-04 | Redelegation when `allow_redelegation` is false | DENY | `redelegation_disallowed` | 403 | 
| NEG-05 | Audience (`aud`) mismatch | DENY | `invalid_audience` | 403 | 
| NEG-06 | Missing/invalid DPoP or `cnf.jkt` mismatch | DENY | `invalid_dpop` | 401 | 
| NEG-07 | DPoP `ath` hash mismatch | DENY | `invalid_ath` | 401 | 
| NEG-08 | Untrusted grant issuer/signature | DENY | `invalid_issuer` | 401 | 
| NEG-08a | Refresh required on 400s cache vs 300s `max_status_age` with `endpoint_reachable: false` (401 on replay of P1; 200 with fresh P2) | FAIL-CLOSED / DENY / ALLOW | `revocation_unreachable` | 503 / 401 / 200 | 
| NEG-09 | Expired grant (`exp`) | DENY | `token_expired` | 401 | 
| NEG-10a | Confirmed replay of `COMMITTED` single-use `jti` | DENY | `grant_replayed` | 403 | 
| NEG-10b | Post-dispatch lost-response retry on single-use action (same request ID -> `operation-in-flight`; new request ID -> `action-in-flight`); provider confirms acceptance | HOLD / AMBIGUOUS | `operation-in-flight` / `action-in-flight` | 409 / 503 | 
| NEG-10c | Pre-dispatch worker halt with uncertain outcome: remains open/unresolved in `IN_FLIGHT` while pending; settled to `ABORTED` requiring re-auth (403) if provider confirms non-execution | HOLD / AMBIGUOUS / DENY | `operation-in-flight` / `reauth_required` | 409 / 503 / 403 | 
| NEG-11 | Revoked token in chain (root, intermediate, or refreshed leaf) | DENY | `revoked` | 401 | 
| NEG-12 | Stale status (`age >= max_status_age`, e.g., 300s vs 300s limit), unreachable endpoint, or status list conflict / unmapped value | FAIL-CLOSED | `revocation_stale` / `status_unknown` | 503 | 
| NEG-13 | Unenforceable aggregate constraint (e.g., `max_subtree`) at an offline/stateless PEP | FAIL-CLOSED | `unenforceable_constraint` | 503 | 
| NEG-14 | Non-WIMSE receiver observation worked example (ASIN-HHC ledger seq 807; `coverage_complete: false`, `non_wimse_source: true`, 3 documented residual full-fixture errors outside `receiver_observation`) | UNVERIFIED | `unverified` (non-WIMSE gap) | N/A | 

# 6. Security Considerations

Separating confirmed replay (NEG-10a, `grant-replayed`) from in-flight or ambiguous retries (NEG-10b, `operation-in-flight` / `action-in-flight`) prevents both duplicate side effects and misleading failure signals during network or worker response loss. Implementations MUST ensure state transitions between `IN_FLIGHT`, `COMMITTED`, and `ABORTED` are atomic and bound to authenticated grant/holder context so unauthenticated probing cannot enumerate grant execution states.

# 7. IANA Considerations

This document makes no requests of IANA.

# 8. References

## 8.1. Normative References

* **[RFC2119]** Bradner, S., "Key words for use in RFCs to Indicate Requirement Levels", BCP 14, RFC 2119, DOI 10.17487/RFC2119, March 1997, <https://www.rfc-editor.org/info/rfc2119>.

* **[RFC4648]** Josefsson, S., "The Base16, Base32, and Base64 Data Encodings", RFC 4648, DOI 10.17487/RFC4648, October 2006, <https://www.rfc-editor.org/info/rfc4648>.

* **[RFC8174]** Leiba, B., "Ambiguity of Uppercase vs Lowercase in RFC 2119 Key Words", BCP 14, RFC 8174, DOI 10.17487/RFC8174, May 2017, <https://www.rfc-editor.org/info/rfc8174>.

* **[RFC9449]** Fett, D., Campbell, B., Tonge, J., Bradley, J., and H. Tschofenig, "OAuth 2.0 Demonstrating Proof-of-Possession (DPoP)", RFC 9449, DOI 10.17487/RFC9449, September 2023, <https://www.rfc-editor.org/info/rfc9449>.

* **[RFC9728]** Jones, M., Hunt, P., and A. Parecki, "OAuth 2.0 Protected Resource Metadata", RFC 9728, DOI 10.17487/RFC9728, April 2025, <https://www.rfc-editor.org/info/rfc9728>.

* **[MCP]** Model Context Protocol Workgroup, "Model Context Protocol Specification", Revision 2026-07-28, July 2026.

## 8.2. Informative References

* **[I-D.ietf-wimse-arch]** WIMSE Working Group, "Workload Identity in Multi System Environments (WIMSE) Architecture", Work in Progress, draft-ietf-wimse-arch-09, November 2026.

* **[I-D.ietf-wimse-workload-identity-practices]** WIMSE Working Group, "Workload Identity Practices", Work in Progress, draft-ietf-wimse-workload-identity-practices-09, November 2026.

* **[I-D.ietf-wimse-workload-creds]** WIMSE Working Group, "Workload Identity Credentials", Work in Progress, draft-ietf-wimse-workload-creds.

* **[I-D.ietf-wimse-http-signature]** WIMSE Working Group, "HTTP Message Signatures for Workload Identity", Work in Progress, draft-ietf-wimse-http-signature-08, October 2026.

* **[I-D.ietf-wimse-aims]** WIMSE Working Group, "AI Identity Management System", Work in Progress, draft-ietf-wimse-aims-01, November 2026.

* **[I-D.hulea-wimse-agent-mandate]** Hulea, et al., "Agent Mandate", Work in Progress, draft-hulea-wimse-agent-mandate-01, November 2026.

* **[I-D.reece-wimse-cross-org-delegation]** Reece, et al., "Cross-Organization Delegation", Work in Progress, draft-reece-wimse-cross-org-delegation-02, August 2026.

* **[I-D.molas-agent-principal-refs]** Molas, M., "Chain-Scoped Principal References for Delegated Agent Workloads", Work in Progress, draft-molas-agent-principal-refs.

* **[I-D.tanase-ain-authoritative-resolution]** Tanase, E., "AIN Authoritative Resolution", Work in Progress, draft-tanase-ain-authoritative-resolution-01.

* **[I-D.asor-wimse-agent-delegation-chain]** Asor, R., "WIMSE Agent Delegation Chain", Work in Progress, draft-asor-wimse-agent-delegation-chain-04.

* **[I-D.gilda-audit-agent-audit-record]** Gilda, et al., "Agent Audit Record Format", Work in Progress, draft-gilda-audit-agent-audit-record.

* **[EMILIA]** Schrock, I., "EMILIA Protocol: Execution Management, Idempotency, and Lifecycle Interoperability for Agents", Work in Progress, 2026.

# Appendix A. Changes from -00 to -01

* Refined single-use grant error handling by separating confirmed replay (NEG-10a, HTTP 403, `urn:ietf:params:wimse:error:grant-replayed`) from request-level post-dispatch in-flight retry (NEG-10b, HTTP 409/503, `urn:ietf:params:wimse:error:operation-in-flight` / `urn:ietf:params:wimse:error:action-in-flight`) and pre-dispatch worker halt / non-execution verification (NEG-10c, HTTP 409/503/403), incorporating use cases contributed via EMILIA Protocol.

* Expanded Section 3.4 with a deterministic three-state lifecycle machine (`IN_FLIGHT`, `COMMITTED`, `ABORTED`), clarifying that `AMBIGUOUS` is a reconciliation condition rather than a fourth persisted state, defining `(sub, action_id)` identity semantics, and specifying authorization rules for cached outcome retrieval.

* Added Section 2.3 defining the `WIMSE-Delegation-Chain` wire format (`base64url`-encoded UTF-8 JSON array), ordering, canonicalization, validation order, and example HTTP request and RFC 9457 Problem Details error response.

* Added deterministic subset comparison rules for `authorization_details` (`type`, `scopes`, `constraints`) in Section 3.2.

* Unified Section 2.2 delegation claim mapping (`sub` invariant principal, `client_id` acting workload per hop, `par_hash` parent linkage) and pinned references to `draft-asor-wimse-agent-delegation-chain-04`.

* Updated Problem Statement, Audit Correlation, and Security Considerations to reflect ambiguous-outcome state tracking.

* Incorporated unenforceable aggregate constraint handling (NEG-13, HTTP 503, `outcome_class = could_not_verify` / `reason_code = unenforceable_constraint`) for stateless or offline PEPs, alongside coordinated allocation references to `draft-asor-wimse-agent-delegation-chain-04` Section 9.4.

* Aligned Section 3.5 freshness semantics with `draft-asor-wimse-agent-delegation-chain-04` Section 6.5: anchored `max_status_age` to the status list's `iat`, changed freshness eligibility to the half-open interval `[0, max_status_age)` (treating `age == max_status_age` as unusable), clarified that both `exp` and `max_status_age` limits apply (`min(exp, iat + max_status_age)`), added fail-closed `status_unknown` handling for future `iat`, missing, or malformed status artifacts, and distinguished `status_unknown` from `revocation_unreachable` and explicit `revoked` reason codes in the conformance matrix.

* Corrected the `[RFC9728]` normative reference to Jones, Hunt, and Parecki, April 2025.

* Added trust anchor key separation and per-issuer key registration constraints in Section 3.3, aligned `authorization_details` to `(type, scopes, constraints)`, noted the stricter depth rule relative to step 3, clarified step 7 / step 8 references in Section 1.1, and linked audit correlation (`jti`, `par_hash`) to `draft-gilda-audit-agent-audit-record` Section 4.7.

* Added trust-plane / enforcement-plane cross-reference note in Section 2.1 pointing to Sections 10.1.1, 10.5, 10.7, 10.9, and 10.10 of `draft-tanase-ain-authoritative-resolution-01`.

* Added `SHOULD` 8-16 KB header sizing budget and HTTP 431 fail-closed handling for `WIMSE-Delegation-Chain` in Section 3.3.

* Required signed-answer binding control and `DT_0` `client_id` seed alignment in `POS-03` (Section 5.1).

* Aligned Section 4 with the `nti-spec` receipt JSON schema and fail-closed `INCONCLUSIVE` verdict mapping from `conformance/schema/`.

* Added support for chain-scoped `DT_0.sub` principal references resolvable only by the root issuer ([I-D.molas-agent-principal-refs]) with byte-for-byte equality constraints across hops, and updated MCP Streamable HTTP transport bindings to MCP Revision 2026-07-28 with RFC 9728 Protected Resource Metadata discovery and DPoP challenge parameters.

* Incorporated the recomputable `receiver_observation` evidence bundle (`protected_receiver_id`, `in_scope_paths` with `coverage_complete`, `denied_at_unix`, `denial_reason_code`, `observation_deadline_unix` with clock source, `arrival_log_digest` with algorithm and canonicalization, and the three-state outcome enum `refuted` / `supported` / `unverified`) into Section 5.2.1, preserving the rule that partial coverage cannot be reported as `supported`.

* Assigned `NEG-14` to the ASIN-HHC non-WIMSE worked example (QUEST-004 claim #2 settlement, ledger seq 807), documenting its clean `receiver_observation` validation (`unverified` grade) and three intentional residual full-fixture schema errors (`grant_chain`, `trust_anchors.max_status_age_secs`, `trust_anchors.clock_skew_secs`).

* Updated Section 5.2 conformance rows for `NEG-08a` (initial `revocation_unreachable` reason when `endpoint_reachable` is false on a 400s cache refresh) and `NEG-10c` (including `503` alongside `409` while unresolved, keeping `403` for confirmed pre-dispatch non-execution), and clarified receiver-observation attribution edge cases (`C1` vs `C2` and unattributed first records).

* Refreshed Informative References with current WIMSE working group and related individual draft revisions.

* Spelled out `Ezell Applied Intelligence` in full in the document header.

# Appendix B. Implementation Status

This section records the status of known implementations of the protocol defined in this specification, in accordance with RFC 7942.

* **Citadel Protocol Reference Verifier**: Reference implementation demonstrating PEP delegation chain validation, monotonic attenuation checking, and DPoP cryptographic binding verification.

* **EMILIA Protocol Reference Engine**: Reference implementation implementing two-tier operation/action idempotency tracking, post-dispatch lost-response recovery, and authoritative pre-call non-execution provider reconciliation.

# Acknowledgements

The author wishes to thank Iman Schrock for valuable contributions and architectural insights on lost-response retry ambiguity, operation vs. action tracking decoupling, and pre-call non-execution provider reconciliation from the EMILIA Protocol, Songbo Bu for comparing Section 4.2 against Principal Binding -09 Section 8.1.3, sharing paired traces, and flagging the status-lookup regression assertion on retry, J S He for contributions regarding unenforceable aggregate constraints and audit verification boundaries, Marc Miro i Rierola for off-list review on chain-scoped `DT_0.sub` principal references and MCP 2026-07-28 / RFC 9728 Protected Resource Metadata, Rafael Asor for reviewing `-00` against `draft-asor-wimse-agent-delegation-chain`, mapping NEG-01 through NEG-12 for Section 6.5, and flagging the `[0, max_status_age)` freshness boundary and terminology corrections, Abisheak P for contributing the `nti-spec` receipt JSON schema and fail-closed `INCONCLUSIVE` logic in `conformance/schema/`, Yunpeng for flagging MCP Streamable HTTP wire-level edge cases across SSE and POST, Ravindra Annam for adversarial scenario, multi-path receiver observation, and status-freshness review, Elena Tanase for sharing `draft-tanase-ain-authoritative-resolution-01` and discussing the trust-plane / enforcement-plane split, Pavan Kumar Dubasi for implementer review from the Attestix side, Dick Brooks for OT/industrial messaging context (OpenFMB, offline OT gateways, and PQC boundaries), and Dennis Christie (ASIN-HHC) for the `receiver_observation` field mapping and non-WIMSE gap analysis (noting that ASIN-HHC is not a WIMSE implementation).

# Author's Address

Theo Ezell
Organization: Ezell Applied Intelligence
Email: theo.ezell@gmail.com

Mikhail Sergeev
Organization: Independent Researcher
URI: https://orcid.org/0009-0001-6443-855X
Email: mikhailsergeev369@gmail.com