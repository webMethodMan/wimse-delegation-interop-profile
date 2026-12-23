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
Internet-Drafts are working documents of the Internet Engineering Task Force (IETF). Note that other groups may also distribute working documents as Internet-Drafts. The list of current Internet-Drafts is at https://datatracker.ietf.org/drafts/current/.
Internet-Drafts are draft documents valid for a maximum of six months and may be updated, replaced, or obsoleted by other documents at any time. It is inappropriate to use Internet-Drafts as reference material or to cite them other than as "work in progress."
This Internet-Draft will expire on June 15, 2027.

# Copyright Notice

Copyright (c) 2026 IETF Trust and the persons identified as the document authors. All rights reserved.
This document is subject to BCP 78 and the IETF Trust's Legal Provisions Relating to IETF Documents (https://trustee.ietf.org/license-info) in effect on the date of publication of this document. Please review these documents carefully, as they describe your rights and restrictions with respect to this document.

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

  * 3.2. Monotonic Attenuation, Lifetime Bounds, and Redelegation Bounds

    * 3.2.1. Request Authorization Against the Leaf Grant

  * 3.3. Proof-of-Possession Binding, Chain Authorization, and Trust Anchors

  * 3.4. Single-Use Grant Lifecycle and Dual-Record State Machine

  * 3.5. Freshness and Revocation Propagation

  * 3.6. Deterministic Error Mapping and Precedence

* 4. Execution Provenance and Audit Correlation

* 5. Conformance Matrix

  * 5.1. Positive Conformance Cases

  * 5.2. Negative and Edge-Case Conformance Matrix

  * 5.2.1. Generic `receiver_observation` Evidence Rule

* 6. Security Considerations

* 7. IANA Considerations

* 8. References

  * 8.1. Normative References

  * 8.2. Informative References

* Appendix A. Changes from -00 to -01

* Appendix B. Implementation Status

* Appendix C. Non-WIMSE Receiver Observation Worked Example (ASIN-HHC, NEG-14)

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

This profile specifies normative interoperability requirements for delegation tokens, proof-of-possession binding, single-use grant state transitions, error signaling, and audit correlation across **HTTP and MCP Streamable HTTP transports**.
This document does not define a new cryptographic cipher suite, replace OAuth 2.0 or DPoP, or mandate a specific ledger or storage engine.

## 1.3. Terminology and Conventions

The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD", "SHOULD NOT", "RECOMMENDED", "NOT RECOMMENDED", "MAY", and "OPTIONAL" in this document are to be interpreted as described in BCP 14 [RFC2119] [RFC8174] when, and only when, they appear in all capitals, as shown here.

Additional terms used in this specification:

* **Delegation Grant**: A signed JWT [RFC7519] / JWS [RFC7515] assertion conveying delegated authority from a principal or upstream workload to a downstream workload subject to attenuation and lifetime bounds.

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

To align cleanly with `draft-asor-wimse-agent-delegation-chain-04`, each delegation token (`DT_i`, a compact JWS [RFC7515] carrying a JWT payload [RFC7519]) separates the invariant principal from the acting workload at each hop:

* **Principal Subject (`sub`)**: Invariant identifier of the originating principal across the entire chain. Derived tokens MUST satisfy byte-for-byte equality (`DT_i.sub == DT_0.sub`). Any `sub` mismatch across hops in the chain fails closed with HTTP 403 Forbidden (`grant_replayed`). In the root token (`DT_0`), `DT_0.sub` MAY use a chain-scoped principal reference resolvable only by the `DT_0` issuer [I-D.molas-agent-principal-refs].

* **Acting Workload (`client_id`)**: Identifier of the specific agent or workload authorized to exercise `DT_i` at hop `i`.

* **Issuer (`iss`)**: Authority that minted and signed `DT_i`.

* **Grant Identifier (`jti`) & Validity Window (`iat`, `nbf`, `exp`)**: Unique identifier and Unix epoch validity bounds for `DT_i`.

* **Confirmation Key (`cnf`)**: Holder proof-of-possession key claim [RFC7800]. When an upstream token carries `cnf.jwk`, the PEP computes its RFC 7638 JWK SHA-256 thumbprint (unpadded `base64url`) [RFC7638] to derive `cnf.jkt`. If both `cnf.jwk` and `cnf.jkt` are present, they MUST agree byte-for-byte; otherwise fail closed with HTTP 401 Unauthorized (`invalid_dpop`).

* **Parent Linkage (`par_hash`)**: Unpadded `base64url(SHA-256(ASCII(JWS Signing Input)))` of the immediate parent token `DT_{i-1}` (matching `draft-asor-wimse-agent-delegation-chain-04`). Required for every child token `DT_i` (`i > 0`); MUST be omitted on the root token `DT_0`. Legacy references to `parent_hash` in earlier revisions map 1:1 to `par_hash`.

* **Depth Bounds (`del_depth`, `del_max_depth`)**: Within this profile, `del_max_depth` is a strictly positive integer (`>= 1`) representing the **maximum chain length** (total number of tokens in the chain, including `DT_0`). `DT_0` has `del_depth = 0`, and **every** derived child token `DT_i` (`i > 0`) **MUST** explicitly carry both `del_depth` and `del_max_depth`, satisfying `DT_i.del_depth == DT_{i-1}.del_depth + 1` and `DT_i.del_max_depth <= DT_{i-1}.del_max_depth`. Omission of either claim on any token fails closed with HTTP 403 Forbidden (`depth_exceeded`). Every token (including the leaf) MUST satisfy **`del_depth < del_max_depth`**. Remaining child hops equal `del_max_depth - del_depth - 1` (e.g., `del_max_depth = 1` permits only `DT_0` at `del_depth = 0` and rejects any child at `del_depth = 1`).

  * *Upstream Alignment Note:* `draft-asor-wimse-agent-delegation-chain-04` and `draft-niyikiza-oauth-attenuating-agent-tokens-02` define `del_max_depth` semantics differently, and `asor-04` defers shared claim registration to `niyikiza-02`. Until those drafts reconcile the definition, implementations translating between profiles MUST NOT assume numeric equivalence without explicit conversion.

* **Redelegation Flag (`allow_redelegation`)**: Profile extension boolean claim controlling whether a workload MAY mint a child token from `DT_i`. If omitted, implementations MUST treat `allow_redelegation` as `false` (fail closed). (See Section 7 regarding registration.)

* **Structured Authority (`authorization_details` [RFC9396])**: This profile defines a **profile-local representation** using a JSON array of `{type, scopes, constraints}` objects with keyed constraint objects (`path_prefix`, `max_amount`, `allowed_resources`) to support general HTTP and MCP resource delegation (Section 3.2). By contrast, `draft-asor-wimse-agent-delegation-chain-04` (Sections 4 and 10) specifies a single `agent_delegation` detail entry whose constraints are encoded as objects containing `key` plus a member named for the constraint type (`prefix`, `max`, `one_of`). The table below documents the structural correspondence; where this profile adds stricter checks (such as segment-boundary path matching), it is a **stricter profile refinement** rather than a lossless 1:1 equivalence:

| Profile-Local Field (`authorization_details`) | Upstream `agent_delegation` Encoding (`asor-04`) | Attenuation / Validation Rule |
| :--- | :--- | :--- |
| `type` (detail object) | `"type": "agent_delegation"` (single detail required) | Profile allows an array of details; mapping applies only when translating into `-04`'s single `agent_delegation` object. |
| `scopes` (string array) | `"scopes": [...]` (per `-04` scope syntax) | Duplicate entries rejected; child scopes MUST be a subset of parent scopes. |
| `path_prefix` (JSON string) | `{ "key": "path_prefix", "prefix": "<path>" }` | Upstream enforces plain string prefix; this profile additionally requires `/` segment-boundary matching (stricter profile refinement). |
| `max_amount` (JSON number) | `{ "key": "max_amount", "max": <num> }` | Child value MUST be non-negative and `<=` parent value. |
| `allowed_resources` (JSON string array) | `{ "key": "allowed_resources", "one_of": [...] }` | Duplicate entries rejected; child array MUST be a subset of parent array. |

* **Non-Translatable / Fail-Closed Rules (Compatibility Mode):** When translating between this profile and `draft-asor-wimse-agent-delegation-chain-04`, implementations MUST fail closed rather than silently dropping or broadening authority:

  * **Multiple or unsupported detail types:** An `authorization_details` array containing more than one entry or any detail whose `type` is not `"agent_delegation"` MUST fail closed with HTTP 400 Bad Request (`unsupported_authorization_detail`). Never drop extra detail entries during translation.

  * **`path_prefix` widening protection:** Translating a profile `path_prefix` into Asor `-04`'s plain string `prefix` is **forbidden** unless the target verifier explicitly enforces `/` segment-boundary matching (or the normalized `path_prefix` ends with a trailing `/` and no adjacent-path ambiguity exists). If the target verifier cannot enforce segment-boundary matching, translation MUST fail closed with HTTP 403 Forbidden (`unsafe_constraint_translation`) rather than broadening `/org/a` to match `/org/ab`.

  * **Unsupported scope values or constraint keys:** Any unrecognized scope token or constraint key without a defined mapping MUST fail closed with HTTP 400 Bad Request (`unsupported_constraint`).

  * **Accepted `authorization_details.type` Values (Native Evaluation):** A native profile PEP MUST accept only `authorization_details` entries whose `type` is explicitly supported and implemented by that PEP (for this profile baseline, `"agent_delegation"`). If a delegation token contains **any** `authorization_details` entry with a `type` whose semantics the PEP does not implement (even when parent and child `type` values match), the PEP MUST fail closed with HTTP 400 Bad Request (`unsupported_authorization_detail`) rather than falling back to string-equality attenuation.

## 2.3. Wire Format and HTTP Header Binding (`WIMSE-Delegation-Chain`)

Implementations transporting a delegation chain over HTTP or MCP Streamable HTTP MUST encode the chain in the `WIMSE-Delegation-Chain` HTTP header field as a strict UTF-8 JSON array of compact JWS [RFC7515] strings, encoded using unpadded `base64url` ([RFC4648], Section 5).

* **Inner JWS JSON Parsing:** Both the protected header JSON and the payload JSON inside each compact JWS `DT_i` MUST be valid strict UTF-8 JSON (RFC 8259) with **no duplicate member names**. Implementations MUST reject duplicate keys, trailing commas, comments, or unpaired UTF-16 surrogates with HTTP 400 Bad Request (`invalid_delegation_chain`). *(Profile-specific rule: unlike `draft-asor-wimse-agent-delegation-chain-04`, which additionally requires byte-for-byte RFC 8785 JCS serialization and numeric restrictions inside JWS payloads, this profile checks strict UTF-8 RFC 8259 syntax and duplicate-key rejection rather than re-serializing JWS bodies to JCS. Implementations operating in `asor-04` strict-canonical mode MUST apply RFC 8785 JCS verification as well.)*

* **Ordering and Leaf Equality:** Element `0` MUST be the root delegation token (`DT_0`), and each subsequent element `i` (`1 <= i < n`) MUST be a child token directly derived from element `i - 1`. The final element (`DT_{n-1}`) MUST be **byte-for-byte identical** to the token presented in the `Authorization: DPoP <token>` header so DPoP `ath` binding covers the exact leaf of the verified chain.

* **Forwarding vs. Redelegation:** Transparent intermediaries and relays MUST forward the exact `WIMSE-Delegation-Chain` header string received from upstream without re-encoding or reordering elements. A **redelegating issuer** that mints a new child token `DT_n` MUST decode the upstream array, append `DT_n` without altering any prior element `DT_0 .. DT_{n-1}`, and re-encode the resulting array as unpadded `base64url`.

* **Duplicate, Empty, Missing, and Malformed Headers:** Exactly one `WIMSE-Delegation-Chain` header field MUST be present. Missing headers, duplicate header fields, invalid `base64url`, invalid UTF-8, non-array JSON, **empty chain arrays (`[]`)**, duplicate array entries (identical JWS strings within the header array), or non-string array entries MUST fail closed with HTTP 400 Bad Request (`urn:ietf:params:wimse:error:invalid-delegation-chain`). Duplicate entries inside a token's `scopes` or `allowed_resources` arrays are evaluated during Step 3 semantic validation (Section 3.2).

* **`Idempotency-Key` (`request_id`) and `action_id` Requirements:** On mutating or protected calls requiring idempotency:

  * `Idempotency-Key` MUST be a single HTTP header carrying a non-empty ASCII token (`1-128` characters matching `[A-Za-z0-9._:-]`). Missing `Idempotency-Key` MUST fail closed with HTTP 400 Bad Request (`urn:ietf:params:wimse:error:missing-idempotency-key`); duplicate headers or malformed syntax MUST fail closed with HTTP 400 Bad Request (`urn:ietf:params:wimse:error:invalid-delegation-chain`).

  * `action_id` (in the JSON request body) MUST be a non-empty UTF-8 string (`1-128` characters, no leading or trailing whitespace). Missing `action_id` on calls requiring action idempotency MUST fail closed with HTTP 400 Bad Request (`urn:ietf:params:wimse:error:missing-action-id`). Conflicting `action_id` values against an existing lifecycle record return HTTP 403 Forbidden (`grant_replayed`) for the same `jti` or HTTP 409 Conflict (`action_conflict`) for a fresh `jti`.

* **Fixed Maximum Header Size:** Receivers MUST enforce a maximum serialized `WIMSE-Delegation-Chain` field value length of **16,384 bytes (16 KB)**. Values exceeding 16,384 bytes MUST fail closed with HTTP 431 Request Header Fields Too Large (`urn:ietf:params:wimse:error:header-too-large`) rather than truncating or dropping headers.

* **Validation Order (First Failure Wins):** A PEP receiving a request MUST execute checks in the following order, and the **first failing check** determines the HTTP status, Problem Details response ([RFC9457]), and audit classification (Section 3.6):

  1. Presence, uniqueness, and 16 KB size check of `WIMSE-Delegation-Chain`, followed by strict `base64url`, UTF-8, non-empty JSON array parsing (including duplicate array entry rejection and inner JWS JSON checks), and `Idempotency-Key` / `action_id` syntactic checks.

  2. Leaf token byte-for-byte equality between `DT_{n-1}` and `Authorization: DPoP <token>`, plus DPoP proof signature, `htm`, `htu`, `ath`, and leaf `cnf.jkt` binding (Section 3.3).

  3. Chain authorization and continuity: parent-holder-to-child-issuer key and `iss` binding (Section 3.3), `par_hash` linkage, `sub` equality, token self-validity and parent-child `iat`/`nbf`/`exp` lifetime bounds (Section 3.2), `iss` trust roots, `aud`, `del_depth`/`del_max_depth`, `allow_redelegation`, and monotonic `authorization_details` attenuation (including duplicate `scopes`/`allowed_resources` rejection and fail-closed translation checks).

  4. **Leaf-token request authorization (action check):** Match the incoming HTTP/MCP request against at least one supported `authorization_details` entry in the leaf token `DT_{n-1}` (`scopes`, `path_prefix`, `max_amount`, `allowed_resources`) as specified in Section 3.2.1. Any out-of-bounds, missing, or ambiguous request attribute fails closed with HTTP 403 Forbidden (`action_unauthorized`).

  5. Revocation status freshness and revocation check (Section 3.5).

  6. Single-use grant redemption and action idempotency state machine (Section 3.4).

### Example Request

```
POST /mcp/tools/write HTTP/1.1
Host: mcp.example.org
Content-Type: application/json
Authorization: DPoP <leaf-grant-token>
DPoP: <dpop-proof-jwt>
WIMSE-Delegation-Chain: <base64url-encoded JSON array [DT_0, DT_1]>
Idempotency-Key: req-9f8e7d6c

{"action_id":"act-001","params":{"path":"/org/project-alpha/docs","amount":25,"resource_id":"res-42"}}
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

A PEP MUST verify that the target resource server is an intended audience (`aud`) of the presented leaf grant and MUST fail closed with HTTP 403 Forbidden (`invalid_audience`) if audience validation fails.

## 3.2. Monotonic Attenuation, Lifetime Bounds, and Redelegation Bounds

When validating each token `DT_i` and derived child relationship (`DT_i` from `DT_{i-1}`, `i > 0`):

* **Token Self-Validity & PEP Clock Checks:** On every token `DT_i` in the chain:

  * `exp > iat` MUST hold; if `nbf` is present, `exp > nbf` MUST hold.

  * A token is accepted for use when `iat <= current_time + clock_skew_secs` and (if `nbf` is present) `nbf <= current_time + clock_skew_secs`, meaning tokens dated up to `clock_skew_secs` in the future are accepted to tolerate clock drift. If `nbf` is omitted, no separate `nbf` check applies beyond `iat`. Values strictly greater than `current_time + clock_skew_secs` MUST fail closed with HTTP 401 Unauthorized (`token_not_yet_valid`).

  * `current_time < exp + clock_skew_secs` MUST hold; expired tokens fail closed with HTTP 401 Unauthorized (`token_expired`).

* **Parent-Child Lifetime Bounds (for every hop `i > 0`):**

  * `DT_i.iat >= DT_{i-1}.iat` (strictly no pre-dating the parent token).

  * If both `DT_i` and `DT_{i-1}` carry `nbf`, `DT_i.nbf >= DT_{i-1}.nbf`.

  * `DT_i.exp <= DT_{i-1}.exp`.
    Any violation of these parent-child bounds MUST be rejected with HTTP 403 Forbidden (`validity_widened`).

* **Monotonic Authority Attenuation:** The child's permitted `authorization_details` ([RFC9396]) (`type`, `scopes`, `constraints`) MUST be a strict or equal subset of the parent's permitted authority. Widening scope or adding ungranted capabilities MUST be rejected with HTTP 403 Forbidden (`scope_widened`).

* **Closed Constraint Registry and Deterministic Subset Rules:** A child's `authorization_details` array is a valid attenuation of its parent's array if and only if every object `C` in the child matches at least one object `P` in the parent such that:

  * `C.type == P.type` (exact string match).

  * `C.scopes` and `P.scopes` are JSON arrays treated as sets; duplicate entries MUST be rejected with HTTP 403 Forbidden (`scope_widened`). Every string in `C.scopes` MUST appear in `P.scopes`.

  * **Closed constraint keys:** This profile defines three normative constraint keys (mapped to `asor-04` per Section 2.2):

    * `path_prefix` (JSON string): Must begin with `/` and contain no empty path segments (`//` MUST be **rejected**, not collapsed), no `.` or `..` segments, and no percent-encoded slashes (`%2F` / `%2f`) or percent-encoded dots (`%2E` / `%2e`). For comparison, define `norm(p)` by stripping a single trailing `/` unless `p == "/"` (so `norm("/org/a") == norm("/org/a/") == "/org/a"` and `norm("/") == "/"`). A child prefix `C` is a valid attenuation of parent prefix `P` **if and only if** either:

      * `norm(P) == "/"` (root permits any valid child prefix), **or**

      * `norm(C) == norm(P)` (equal prefix), **or**

      * `norm(C)` begins with `norm(P) + "/"` (strict segment-boundary descendant).
        Trailing slashes are otherwise ignored for segment-boundary matching, so `P = "/org/a"` permits `C = "/org/a"`, `C = "/org/a/"`, and `C = "/org/a/b"` (**valid**), and **MUST reject** `C = "/org/ab"` (**invalid**, fails closed with HTTP 403 Forbidden / `scope_widened`). Any syntax or subset violation fails closed with HTTP 403 Forbidden (`scope_widened`).

    * `max_amount` (JSON number): `C.constraints.max_amount <= P.constraints.max_amount`.

    * `allowed_resources` (JSON array of strings, duplicates rejected with HTTP 403 Forbidden / `scope_widened`): Treated as a set; `C.constraints.allowed_resources` MUST be a subset of `P.constraints.allowed_resources`.

  * For every constraint key `k` present in `P.constraints`, `k` MUST be present in `C.constraints` and satisfy its comparison rule above.

  * A child **MAY** add a **recognized** constraint key from the closed set above that was absent from `P.constraints` (further narrowing is permitted).

  * Any **unknown or unsupported** constraint key present in either `P.constraints` or `C.constraints` MUST fail closed: unknown keys in `C` not authorized by `P` return HTTP 403 (`scope_widened`); unsupported aggregate constraints (e.g., `max_subtree`) on a stateless/offline PEP return HTTP 503 (`unenforceable_constraint`, NEG-13).

* **Redelegation Flag:** If the parent grant sets `allow_redelegation` to `false` (or omits it), any derived child grant MUST be rejected with HTTP 403 Forbidden (`redelegation_disallowed`).

* **Depth Bounds:** Every token in the chain (including the leaf) MUST satisfy **`del_depth < del_max_depth`** (with `del_max_depth >= 1`). Each child MUST carry both `del_depth` and `del_max_depth`, and satisfy `child.del_depth == parent.del_depth + 1` and `child.del_max_depth <= parent.del_max_depth`. Any omission or violation MUST be rejected with HTTP 403 Forbidden (`depth_exceeded`).

* **Signer vs. Holder Separation:** The PEP MUST distinguish the grant signer/issuer from the proof-of-possession holder bound to the current request.

### 3.2.1. Request Authorization Against the Leaf Grant

Chain validity proves only that `DT_{n-1}` is a properly attenuated descendant of `DT_0`; it does **not** by itself authorize the incoming request. In Validation Step 4 (Section 2.3), the PEP **MUST** authorize the actual HTTP or MCP request against at least one `authorization_details` entry `entry` in `DT_{n-1}` whose `type` the PEP implements (baseline: `"agent_delegation"`). All present claims within that matching `entry` MUST be satisfied simultaneously:

* **`entry.scopes` (Operation / Tool Match):** The PEP maps the incoming HTTP method + route template (or MCP tool name and action verb, e.g., `tools/call` on `params.name`) to one or more required scope strings. Every required scope for the operation **MUST** appear in `entry.scopes` (exact byte-for-byte match).

* **`entry.constraints.path_prefix` (Normalized Request Path Match):** Extract the target path from the HTTP request URI (or MCP resource/path argument, e.g., `params.path`). Apply **RFC 3986 syntax-based normalization** ([RFC3986], Section 6.2.2) — reject empty segments (`//`), `.` / `..` segments, and encoded slashes/dots (`%2F`, `%2f`, `%2E`, `%2e`) rather than collapsing or decoding them. Using the same `norm(p)` helper defined above (stripping one trailing `/` except on `"/"`), the request path `R` is authorized **if and only if** `norm(entry.constraints.path_prefix) == "/"`, `norm(R) == norm(entry.constraints.path_prefix)`, or `norm(R)` begins with `norm(entry.constraints.path_prefix) + "/"`. For example, `entry.constraints.path_prefix = "/org/a"` authorizes `/org/a`, `/org/a/`, and `/org/a/b`, and **MUST reject** `/org/ab`, `/org/a%2Fb`, and `/org/a/../b`.

* **`entry.constraints.max_amount` (Numeric Value Bound):** When `entry.constraints.max_amount` is present, the request's mapped monetary or quantitative amount parameter (e.g., `params.amount`) **MUST** be a finite JSON number `>= 0` satisfying `request.amount <= entry.constraints.max_amount`. Missing, negative, non-numeric, or `> entry.constraints.max_amount` values fail closed.

* **`entry.constraints.allowed_resources` (Target Resource Identifier Match):** When `entry.constraints.allowed_resources` is present, the request's mapped discrete resource identifier (e.g., HTTP path/query resource ID or MCP `params.resource_id` / `params.uri`) **MUST** match an entry in `entry.constraints.allowed_resources` (exact byte-for-byte match).

If **no** supported `authorization_details` entry in `DT_{n-1}` satisfies all four checks, or if a required request parameter is missing or malformed under the constraint, the PEP **MUST** fail closed with **HTTP 403 Forbidden** (`action_unauthorized`, `urn:ietf:params:wimse:error:action-unauthorized`, `outcome_class = policy`).

> **Open Question / Request for Reviewer Feedback (Scope & Field Mapping Manifest):** This profile leaves the exact mapping from HTTP routes and MCP tool invocations to `entry.scopes` and request-field locations to deployment configuration, matching `draft-asor-wimse-agent-delegation-chain-04`'s expectation that companion profiles specify action semantics. Reviewers are invited to comment on whether `-02` should standardize:
> 1. **Default scope derivation:** `http:<lowercase_method>:<route_template>` for HTTP requests and `mcp:tool:<params.name>` for MCP `tools/call` invocations; and
> 2. **Optional declarative binding manifest:** static per-endpoint JSON/YAML declarations mapping `operation` -> `required_scopes` and `field_bindings` expressed as RFC 6901 JSON Pointers [RFC6901] (e.g., `{"path_prefix": "/params/ledger_path", "max_amount": "/amount", "allowed_resources": "/account_id"}`).

## 3.3. Proof-of-Possession Binding, Chain Authorization, and Trust Anchors

* **Parent-Holder-to-Child-Issuer Binding (Single Deterministic Rule):** For every derived hop `i > 0`, the PEP **MUST** verify both:

  1. `DT_i.iss` equals the issuer/key identifier explicitly bound to `DT_{i-1}`'s confirmation key (`cnf.jwk` / `cnf.jkt`) in the verifier's trust anchor or key registry, **and**

  2. `DT_i`'s JWS signature verifies under the key identified by `DT_{i-1}`'s holder confirmation key (`cnf.jwk`, or the key whose RFC 7638 JWK SHA-256 thumbprint matches `cnf.jkt`).
     `DT_{i-1}.sub` names the principal, not the issuing delegation agent, and is **not** a valid fallback for `DT_i.iss`. Mismatch on either check MUST fail closed with HTTP 401 Unauthorized (`invalid_issuer`) and return the uniform DPoP `WWW-Authenticate` challenge.

* **DPoP Proof Binding:** Where DPoP [RFC9449] or equivalent sender-constrained proof is required, the PEP MUST verify the proof signature, freshness, HTTP method (`htm`) and URI (`htu`) binding, access/grant token hash (`ath`) binding, and confirmation key thumbprint (`cnf.jkt`, computed per [RFC7638] from `cnf.jwk` when present). As a profile constraint for trust anchor and policy mapping, implementations MUST enforce key separation and per-issuer key registration so the root token `DT_0`'s signing key is explicitly bound to its registered trust anchor.

* **Protected Resource Metadata & Uniform `401` Challenge:** For MCP Streamable HTTP transports conforming to MCP Revision 2026-07-28 [MCP], protected endpoints MUST advertise RFC 9728 Protected Resource Metadata [RFC9728], including `dpop_signing_alg_values_supported` (including `ES256`) and `dpop_bound_access_tokens_required`. All HTTP 401 Unauthorized responses (missing/invalid DPoP proof, `ath` mismatch, `cnf.jkt` mismatch, untrusted issuer signature, not-yet-valid token, expired grant, or revoked token) MUST return the uniform challenge header `WWW-Authenticate: DPoP resource_metadata="...", algs="...", error="invalid_token"`.

## 3.4. Single-Use Grant Lifecycle and Dual-Record State Machine

To eliminate single-use bypasses across differing `action_id` values or payload substitutions, the PEP or target resource server MUST maintain **three logically distinct, atomically updated structures** in linearizable shared storage across all PEP replicas serving the protected receiver:

1. **Grant-Redemption Record (keyed strictly by `jti`):** Permanently records first use of a single-use `jti` bound to `(sub, action_id, op_fingerprint, request_id, cnf.jkt)`.

2. **Action-Idempotency Record (keyed strictly by `(sub, action_id)`):** Tracks execution of the logical side effect across retries and grants.

   * **Retention & Purge Deadline:** `COMMITTED` and `ABORTED` Action-Idempotency Records MUST be retained until `current_time > max(associated jti exp) + clock_skew_secs + reconciliation_window` (or permanently if the receiver requires unbounded single-use idempotency). After that deadline, a deployment MAY purge the Action-Idempotency Record; `action_id` uniqueness is bounded to that retention period, while any Grant-Redemption Record (`jti`) remains permanently stored.

3. **Request-Idempotency Index (atomic unique key `(sub, request_id)`):** Maintained in the same linearizable shared store and written atomically alongside the Grant-Redemption and Action-Idempotency records during the initial `CAS` transition. Maps `(sub, request_id)` to `(jti, action_id, op_fingerprint)`.

   * **Retention & Purge Deadline:** Entries MUST be retained until at least `current_time > max(associated jti exp) + clock_skew_secs + reconciliation_window` (matching the Action-Idempotency Record retention floor). Deployments requiring unbounded idempotency-key uniqueness MUST retain these entries permanently; purging before that deadline is prohibited.

   * **Operation Fingerprint (`op_fingerprint`):** Lowercase hex SHA-256 digest over the UTF-8 canonical string `METHOD + "\n" + ORIGIN + "\n" + NORMALIZED_PATH + "\n" + CANONICAL_QUERY + "\n" + CANONICAL_JSON_BODY`, where:

     * `METHOD` is the uppercase ASCII HTTP method (e.g., `POST`).

     * `ORIGIN` is `scheme://host[:non-default-port]` using lowercase scheme and host, omitting `:80` for `http` and `:443` for `https`. Behind a reverse proxy, the PEP MUST use the **externally addressed origin** (matching the configured public origin / DPoP `htu`), never an internal backend container hostname.

     * `NORMALIZED_PATH` applies **RFC 3986 syntax-based normalization** ([RFC3986], Section 6.2.2): dot-segments removed, unreserved percent-encoded bytes decoded, and remaining percent-encoding hex digits uppercased.

     * `CANONICAL_QUERY` splits the raw query string on `&`, splits each component on the first `=`, treats empty values (`k=`) and bare keys (`k`) as `""`, decodes `+` as space (`0x20`), decodes unreserved percent-encoded bytes, UTF-8 percent-encodes any raw non-ASCII bytes and reserved bytes using uppercase hex (e.g., `%C3%A9`), rejects invalid `%` escape sequences with HTTP 400 Bad Request (`invalid_delegation_chain`), preserves repeated keys, and sorts all `(key, value)` pairs lexicographically by UTF-8 byte order (key first, then value) before joining with `=` and `&` (empty string if no query parameters).

     * `CANONICAL_JSON_BODY` is serialized using **JSON Canonicalization Scheme (JCS)** ([RFC8785]). When the HTTP request body is absent (zero bytes), `CANONICAL_JSON_BODY` is the empty byte sequence `""` (not `{}` or `null`).

   * **Fingerprint Test Vectors (Informative):**

     * *Vector 1 (POST with reordered query params, repeated keys, +/percent-encoding, JCS body):*

       * Raw: `POST https://mcp.example.org/mcp/tools/write?tag=caf%C3%A9&note=hello+world&b=2&b=1` with body `{"params":{"path":"/org/alpha","amount":50},"action_id":"act-001"}`

       * Canonical string: `POST\nhttps://mcp.example.org\n/mcp/tools/write\nb=1&b=2&note=hello%20world&tag=caf%C3%A9\n{"action_id":"act-001","params":{"amount":50,"path":"/org/alpha"}}`

       * Expected digest: `sha256_hex:5c3956c505d72180600072514507575762ad99e7ef7a0f794213f8210cd00d2c`

     * *Vector 2 (GET with absent body and empty query):*

       * Raw: `GET https://mcp.example.org/mcp/tools/status` with absent (0-byte) body

       * Canonical string: `GET\nhttps://mcp.example.org\n/mcp/tools/status\n\n`

       * Expected digest: `sha256_hex:6500765c69ea66ab4850ce62f478ddb27004e4315708309596904291aa388b74`

     * *Vector 3 (POST with empty JSON object body):*

       * Raw: `POST https://mcp.example.org/mcp/tools/ping` with body `{}`

       * Canonical string: `POST\nhttps://mcp.example.org\n/mcp/tools/ping\n\n{}`

       * Expected digest: `sha256_hex:b2e6b1e3cbd22db6a565e7bb9fa56049011446edfa073812798c4f817a2def4b`

   * **Request Identifier (`request_id`):** Carried in `Idempotency-Key` (ASCII token/UUID, `1-128` characters) and enforced uniquely under the key **`(sub, request_id)`**.

### Deterministic State-Machine Check Order (Step 6)

To resolve overlapping conditions unambiguously, the PEP MUST evaluate Step 6 checks in this exact order:

1. **Lifecycle Holder & Principal Binding (`sub`, `cnf.jkt`):** A DPoP proof signature or `cnf.jkt` mismatch against the presented token fails earlier in **Step 2 with HTTP 401 Unauthorized** (`invalid_dpop`). In Step 6, if a valid proof's `sub` or `cnf.jkt` differs from the stored `jti` or `(sub, action_id)` record, fail closed with **HTTP 403 Forbidden** (`grant_replayed`).

2. **Grant-Redemption Check (`jti`):** If `jti` already exists in the Grant-Redemption Record and **any** of `(action_id, op_fingerprint, request_id)` differs from the stored binding, fail closed with **HTTP 403 Forbidden** (`grant_replayed`). An `ABORTED` `jti` MUST NEVER be reused.

3. **Request Identifier Check (`(sub, request_id)`):** If `(sub, request_id)` already exists in the Request-Idempotency Index with a different `action_id` or `op_fingerprint`, fail closed with **HTTP 409 Conflict** (`idempotency_key_reused`).

4. **Action Fingerprint Check (`(sub, action_id)`):** For a *fresh* `jti`, if `(sub, action_id)` already exists in any state (`IN_FLIGHT`, `COMMITTED`, or `ABORTED`) with a different `op_fingerprint`, fail closed with **HTTP 409 Conflict** (`action_conflict`).

5. **State-Specific Transition (`IN_FLIGHT`, `COMMITTED`, `ABORTED`):** Apply the row matching the current persisted state in the table below.

### Persisted States (Three-State Machine)

Each Action-Idempotency Record persists in exactly one of three atomic states. (`AMBIGUOUS` is **not** a persisted state; it is an observable reconciliation condition returned when provider status is unavailable while a record remains in `IN_FLIGHT`.) **Lease expiry alone never proves execution or non-execution**; it only authorizes the gate to initiate provider reconciliation.

| Current State | Event / Trigger (after Checks 1-4 pass) | Next State | Downstream Dispatch | HTTP / Error Type |
| :--- | :--- | :--- | :--- | :--- |
| *(none)* | First valid presentation of fresh `jti` and `(sub, action_id, op_fingerprint, request_id)` | `IN_FLIGHT` | Dispatch once (after atomic CAS write of all three structures) | Proceed to downstream |
| `IN_FLIGHT` | Retry with same `request_id` and `op_fingerprint` (gate knows action is in flight) | `IN_FLIGHT` | None | `409 Conflict` / `urn:ietf:params:wimse:error:operation-in-flight` |
| `IN_FLIGHT` | New `request_id` or new `jti` for same `(sub, action_id)` and `op_fingerprint` | `IN_FLIGHT` | None | `409 Conflict` / `urn:ietf:params:wimse:error:action-in-flight` |
| `IN_FLIGHT` | Provider confirms execution | `COMMITTED` | None | Record receipt digest; return cached result on authorized recovery |
| `IN_FLIGHT` | Provider authoritatively confirms non-execution before dispatch | `ABORTED` | None | `403 Forbidden` / `urn:ietf:params:wimse:error:reauth-required` (new grant required) |
| `IN_FLIGHT` | Provider or gate reconciliation is unavailable (outcome unknown) | `IN_FLIGHT` | None | `503 Service Unavailable` + `Retry-After` (`AMBIGUOUS` outcome) |
| `COMMITTED` | Authorized recovery: matching `sub`, `cnf.jkt`, **original `jti`**, `action_id`, `request_id`, and `op_fingerprint` | `COMMITTED` | None | `200 OK` with cached outcome receipt |
| `COMMITTED` | New `jti` with matching `op_fingerprint`, or replay outside authorized recovery context | `COMMITTED` | None | `403 Forbidden` / `urn:ietf:params:wimse:error:grant-replayed` |
| `ABORTED` | Replay of same `jti` | `ABORTED` | None | `403 Forbidden` / `urn:ietf:params:wimse:error:reauth-required` |
| `ABORTED` | Valid, previously unused `jti` (authorizing the action) + new `request_id` with matching `op_fingerprint` | `IN_FLIGHT` | Dispatch once (old `jti` stays `ABORTED`; store new `jti` and `request_id`) | Proceed to downstream |

**Unambiguous Retry Boundary (`409` vs. `503`):** Implementations MUST return **HTTP 409 Conflict** when the gate **knows** the action is still `IN_FLIGHT`, and **HTTP 503 Service Unavailable with `Retry-After`** when the gate or downstream provider status is **unavailable** and the outcome cannot be established (`AMBIGUOUS`).

## 3.5. Freshness and Revocation Propagation

A PEP MUST reject expired grants (`current_time >= exp + clock_skew_secs`) with HTTP 401 Unauthorized (`token_expired`).
When a current, authoritative status assertion establishes revocation of ANY token in the presented chain (root, intermediate, or leaf, including after a successful refresh of an expired cache entry), the PEP MUST deny the request with HTTP 401 Unauthorized, include the uniform challenge `WWW-Authenticate: DPoP resource_metadata="...", algs="...", error="invalid_token"` [RFC9449] [RFC9728], record `outcome_class = policy` and `reason_code = revoked`, and MUST NOT disclose which hop in the chain was revoked.

To align with Section 6.5 of `draft-asor-wimse-agent-delegation-chain-04`, revocation status freshness MUST follow these rules:

* **Age Calculation:** `max_status_age` MUST be anchored to the status list's `iat` timestamp. Define `age = max(0, current_time - iat)`, clamping any tolerated future `iat` (where `iat <= current_time + clock_skew_secs`) to `0`.

* **Half-Open Interval:** A status assertion is strictly fresh only when `age < max_status_age` (interval `[0, max_status_age)`). When `age == max_status_age` (e.g., `300` against `max_status_age = 300`), the status assertion MUST be treated as stale/unusable.

* **Both Limits Apply (`exp` and `max_status_age`):** When `exp` is present on the status list, **both** `current_time < exp + clock_skew_secs` and `age < max_status_age` MUST hold. An `exp` value in the future MUST NOT extend freshness beyond `max_status_age`.

* **Future `iat`, Missing, and Malformed Status Data:** If `iat > current_time + clock_skew_secs`, if `iat` is missing, or if the status artifact is malformed or contains conflicting/unmapped status values, the PEP MUST fail closed with HTTP 503 Service Unavailable (`outcome_class = availability`, `reason_code = status_unknown`).

* **Reason-Code Precedence (Stale Cache + Unreachable Endpoint):** When a cached status assertion is stale (`age >= max_status_age` or expired) **and** the refresh endpoint is unreachable, **`revocation_unreachable` takes precedence** over `revocation_stale` (HTTP 503 Service Unavailable, `outcome_class = availability`).

## 3.6. Deterministic Error Mapping and Precedence

On any request with multiple faults, the **first failing check** in the Section 2.3 validation order determines the response. Each error code maps to exactly one HTTP status, Problem Details `type` ([RFC9457]), `WWW-Authenticate` header, `outcome_class`, and retry policy:

| Reason Code | HTTP | Problem Details `type` | `WWW-Authenticate` | `outcome_class` | Retryable |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `invalid_delegation_chain` | 400 | `urn:ietf:params:wimse:error:invalid-delegation-chain` | None | `policy` | No |
| `missing_idempotency_key` | 400 | `urn:ietf:params:wimse:error:missing-idempotency-key` | None | `policy` | No |
| `missing_action_id` | 400 | `urn:ietf:params:wimse:error:missing-action-id` | None | `policy` | No |
| `unsupported_authorization_detail` | 400 | `urn:ietf:params:wimse:error:unsupported-authorization-detail` | None | `policy` | No |
| `unsupported_constraint` | 400 | `urn:ietf:params:wimse:error:unsupported-constraint` | None | `policy` | No |
| `invalid_dpop` | 401 | `urn:ietf:params:wimse:error:invalid-dpop` | `DPoP resource_metadata="...", algs="...", error="invalid_token"` | `policy` | No (re-auth) |
| `invalid_ath` | 401 | `urn:ietf:params:wimse:error:invalid-ath` | `DPoP resource_metadata="...", algs="...", error="invalid_token"` | `policy` | No (re-auth) |
| `invalid_issuer` | 401 | `urn:ietf:params:wimse:error:invalid-issuer` | `DPoP resource_metadata="...", algs="...", error="invalid_token"` | `policy` | No (re-auth) |
| `token_not_yet_valid` | 401 | `urn:ietf:params:wimse:error:token-not-yet-valid` | `DPoP resource_metadata="...", algs="...", error="invalid_token"` | `policy` | No (wait/re-auth) |
| `token_expired` | 401 | `urn:ietf:params:wimse:error:token-expired` | `DPoP resource_metadata="...", algs="...", error="invalid_token"` | `policy` | No (re-auth) |
| `revoked` | 401 | `urn:ietf:params:wimse:error:revoked` | `DPoP resource_metadata="...", algs="...", error="invalid_token"` | `policy` | No |
| `scope_widened` | 403 | `urn:ietf:params:wimse:error:scope-widened` | None | `policy` | No |
| `action_unauthorized` | 403 | `urn:ietf:params:wimse:error:action-unauthorized` | None | `policy` | No |
| `unsafe_constraint_translation` | 403 | `urn:ietf:params:wimse:error:unsafe-constraint-translation` | None | `policy` | No |
| `validity_widened` | 403 | `urn:ietf:params:wimse:error:validity-widened` | None | `policy` | No |
| `depth_exceeded` | 403 | `urn:ietf:params:wimse:error:depth-exceeded` | None | `policy` | No |
| `redelegation_disallowed` | 403 | `urn:ietf:params:wimse:error:redelegation-disallowed` | None | `policy` | No |
| `invalid_audience` | 403 | `urn:ietf:params:wimse:error:invalid-audience` | None | `policy` | No |
| `invalid_parent_hash` | 403 | `urn:ietf:params:wimse:error:invalid-parent-hash` | None | `policy` | No |
| `grant_replayed` | 403 | `urn:ietf:params:wimse:error:grant-replayed` | None | `policy` | No |
| `reauth_required` | 403 | `urn:ietf:params:wimse:error:reauth-required` | None | `policy` | No (new grant) |
| `action_conflict` | 409 | `urn:ietf:params:wimse:error:action-conflict` | None | `policy` | No |
| `idempotency_key_reused` | 409 | `urn:ietf:params:wimse:error:idempotency-key-reused` | None | `policy` | No |
| `operation_in_flight` | 409 | `urn:ietf:params:wimse:error:operation-in-flight` | None | `availability` | Poll/reconcile |
| `action_in_flight` | 409 | `urn:ietf:params:wimse:error:action-in-flight` | None | `availability` | Poll/reconcile |
| `header_too_large` | 431 | `urn:ietf:params:wimse:error:header-too-large` | None | `policy` | No |
| `reconciliation_unavailable` | 503 | `urn:ietf:params:wimse:error:reconciliation-unavailable` | None | `availability` | Yes (`Retry-After`) |
| `revocation_unreachable` | 503 | `urn:ietf:params:wimse:error:revocation-unreachable` | None | `availability` | Yes (`Retry-After`) |
| `revocation_stale` | 503 | `urn:ietf:params:wimse:error:revocation-stale` | None | `availability` | Yes (`Retry-After`) |
| `status_unknown` | 503 | `urn:ietf:params:wimse:error:status-unknown` | None | `availability` | Yes (`Retry-After`) |
| `unenforceable_constraint` | 503 | `urn:ietf:params:wimse:error:unenforceable-constraint` | None | `could_not_verify` | Yes (`Retry-After`) |

# 4. Execution Provenance and Audit Correlation

Every PEP decision (allow, deny, hold, or fail-closed) and subsequent execution outcome SHOULD emit a structured audit record containing the chain `jti` values, `par_hash` links, holder `cnf.jkt`, PEP decision reason, and an outcome correlation identifier so downstream auditors can reconstruct exact authority and side-effect history. Keeping correlation identifiers outside the core delegation token draft and binding each token's `jti` and `par_hash` to the gate decision in this profile aligns with the record layout in Section 4.7 of `draft-gilda-audit-agent-audit-record`. Gate Decision Records MUST distinguish `outcome_class = could_not_verify` (`reason_code = unenforceable_constraint`) from policy denials (`outcome_class = policy`) and infrastructure outages (`outcome_class = availability`).

**Receipt Schema Alignment (`nti-spec` / `INCONCLUSIVE`):** When emitting or validating conformance receipts using the `nti-spec` JSON schema in `conformance/schema/`, implementations SHOULD align gate-decision and receiver-observation ambiguity states with the schema's fail-closed `INCONCLUSIVE` verdict: `outcome_class = could_not_verify`, unresolved `availability` errors (`revocation_stale`, `revocation_unreachable`, `status_unknown`), and `receiver_observation` `outcome = unverified` MUST NOT be promoted to pass/allow verdicts.

# 5. Conformance Matrix

## 5.1. Positive Conformance Cases

Implementations SHOULD pass valid baseline flows:

* **POS-01**: Valid single-hop or multi-hop attenuated grant chain with matching `aud`, valid `par_hash` chain, parent-holder-to-child-issuer key and `iss` binding, valid token self-validity and parent-child `iat`/`nbf`/`exp` bounds, `del_depth < del_max_depth`, leaf byte-for-byte equal to `Authorization: DPoP`, and valid DPoP proof succeeds and emits correlated audit event.

* **POS-02**: Single-use grant with a fresh `jti` and `(sub, action_id, op_fingerprint)` transitions `IN_FLIGHT -> COMMITTED` once and executes the target operation once.

* **POS-03**: Post-dispatch lost-response recovery resolves via provider reconciliation, settling the action to `COMMITTED` with zero duplicate side effects and returning the cached execution receipt when `sub`, `cnf.jkt`, **original `jti`**, `action_id`, `request_id`, and `op_fingerprint` all match.

* **POS-04**: Cached status resolution strictly within `[0, max_status_age)` (e.g., `299s` for `max_status_age = 300`, anchored to status list `iat`) and `current_time < exp + clock_skew_secs` succeeds without triggering stale-status fail-closed handling.

* **POS-05**: Token with `iat == current_time + clock_skew_secs` (and `nbf == current_time + clock_skew_secs` when present) is accepted as within the tolerated clock-skew boundary.

* **POS-06**: Valid chain where the incoming HTTP/MCP request matches the leaf token's `entry.scopes`, normalized `entry.constraints.path_prefix` (segment boundary, e.g., `/org/a` authorizing `/org/a/docs`), `amount <= entry.constraints.max_amount`, and `resource_id` in `entry.constraints.allowed_resources` succeeds through Step 4.

## 5.2. Negative and Edge-Case Conformance Matrix

Conformant PEPs MUST handle the following cases deterministically.

### 5.2.1. Generic `receiver_observation` Evidence Rule

The **conformance test harness** (not the PEP) owns `receiver_observation` evidence collection and grading. For zero-arrival assertions on denied requests, the harness MUST identify `protected_receiver_id`, bind every delivery attempt across `required_paths` vs. `observed_paths` (`coverage_complete`), record `denied_at_unix`, `reason_code`, `observation_deadline_unix`, and `arrival_log_digest`, and report one of three verdicts:

* `refuted`: One or more attributable arrivals observed on any in-scope path.

* `supported`: Zero attributable arrivals across all in-scope paths through `observation_deadline_unix` with `coverage_complete: true`.

* `unverified`: Zero observed arrivals on covered paths, but coverage is incomplete. Partial coverage MUST NOT be upgraded to `supported`.

(For an informative non-WIMSE gap mapping example, see Appendix C.)

| Case ID | Condition | Outcome | Reason Code | HTTP |
| :--- | :--- | :--- | :--- | :--- |
| `NEG-01` | Non-monotonic scope/capability widen (e.g., `/org/a` to `/org/ab`) or duplicate `scopes`/`allowed_resources` | DENY | `scope_widened` | 403 |
| `NEG-02` | Broken `par_hash` chain link | DENY | `invalid_parent_hash` | 403 |
| `NEG-03` | Hop depth `del_depth >= del_max_depth`, omitted depth claim, or `del_max_depth < 1` | DENY | `depth_exceeded` | 403 |
| `NEG-04` | Redelegation when `allow_redelegation` is false/omitted | DENY | `redelegation_disallowed` | 403 |
| `NEG-05` | Audience (`aud`) mismatch | DENY | `invalid_audience` | 403 |
| `NEG-06` | Missing/invalid DPoP or `cnf.jkt` mismatch (Step 2) | DENY | `invalid_dpop` | 401 |
| `NEG-07` | `ath` hash mismatch or leaf `Authorization` token | DENY | `invalid_ath` | 401 |
| `NEG-08` | Untrusted grant issuer/signature or child `iss`/key != parent holder key binding | DENY | `invalid_issuer` | 401 |
| `NEG-09a` | Expired grant (`exp`) | DENY | `token_expired` | 401 |
| `NEG-09b` | Future `iat` beyond skew (`iat > now + clock_skew_secs`) | DENY | `token_not_yet_valid` | 401 |
| `NEG-09c` | Future `nbf` beyond skew (`nbf > now + clock_skew_secs`) | DENY | `token_not_yet_valid` | 401 |
| `NEG-09d` | Child token pre-dates parent (`DT_i.iat < DT_{i-1}.iat`) | DENY | `validity_widened` | 403 |
| `NEG-10a` | Confirmed replay of `COMMITTED` single-use `jti` (or `sub`/`cnf.jkt` mismatch) | DENY | `grant_replayed` | 403 |
| `NEG-10b` | Post-dispatch lost-response retry on `IN_FLIGHT` action | HOLD | `operation_in_flight` / `action_in_flight` | 409 |
| `NEG-10c` | Pre-dispatch worker halt; reconciliation unavailable (outcome unknown) | FAIL-CLOSED | `reconciliation_unavailable` | 503 |
| `NEG-10d` | Fresh `jti` with changed `op_fingerprint` on existing `(sub, action_id)` | DENY | `action_conflict` | 409 |
| `NEG-10e` | Pre-dispatch worker halt; provider authoritatively confirms non-execution (`ABORTED`) | DENY | `reauth_required` | 403 |
| `NEG-11` | Revoked token in chain (root, intermediate, or refreshed leaf) | DENY | `revoked` | 401 |
| `NEG-12a` | Stale status cache (`age >= max_status_age`), future `iat`, or malformed list | FAIL-CLOSED | `revocation_stale` / `status_unknown` | 503 |
| `NEG-12b` | Stale status cache (`age >= max_status_age`) and `endpoint_reachable: false` (takes precedence over `revocation_stale` and precedes Step 6 lifecycle checks) | FAIL-CLOSED | `revocation_unreachable` | 503 |
| `NEG-13` | Unenforceable aggregate constraint (e.g., `max_subtree`) at offline/stateless PEP | FAIL-CLOSED | `unenforceable_constraint` | 503 |
| `NEG-14` | Non-WIMSE `receiver_observation` gap mapping (informative; see Appendix C) | INFORMATIVE | `n/a` | n/a |
| `NEG-15` | Empty `WIMSE-Delegation-Chain` array (`[]`) | DENY | `invalid_delegation_chain` | 400 |
| `NEG-16` | Duplicate `WIMSE-Delegation-Chain` HTTP header field | DENY | `invalid_delegation_chain` | 400 |
| `NEG-17` | Malformed `base64url`, invalid UTF-8, duplicate JWS JSON keys, or non-array JSON in header | DENY | `invalid_delegation_chain` | 400 |
| `NEG-18` | `WIMSE-Delegation-Chain` header exceeds 16,384 bytes (e.g., 16,385 bytes) | DENY | `header_too_large` | 431 |
| `NEG-19` | Multiple or non-`agent_delegation` details when translating to `asor-04` | DENY | `unsupported_authorization_detail` | 400 |
| `NEG-20` | `path_prefix` translation to plain prefix without segment-boundary enforcement | DENY | `unsafe_constraint_translation` | 403 |
| `NEG-21` | Native PEP receives chain with unimplemented `authorization_details.type` | DENY | `unsupported_authorization_detail` | 400 |
| `NEG-22a` | Valid chain, but requested HTTP/MCP operation requires a scope absent from leaf `entry.scopes` | DENY | `action_unauthorized` | 403 |
| `NEG-22b` | Valid chain, but normalized request path falls outside leaf `entry.constraints.path_prefix` (e.g., `/org/ab`, `/org/a%2Fb`, or `/org/a/../b` against `/org/a`) | DENY | `action_unauthorized` | 403 |
| `NEG-22c` | Valid chain, but request `amount` exceeds leaf `entry.constraints.max_amount` (or is negative/non-numeric) | DENY | `action_unauthorized` | 403 |
| `NEG-22d` | Valid chain, but requested resource ID is not in leaf `entry.constraints.allowed_resources` | DENY | `action_unauthorized` | 403 |

# 6. Security Considerations

Separating confirmed replay (`grant_replayed`) from known in-flight retries (`operation_in_flight` / `action_in_flight`, HTTP 409) and unavailable reconciliation (`reconciliation_unavailable`, HTTP 503) prevents both duplicate side effects and misleading failure signals. Atomic uniqueness across `jti`, `(sub, action_id)` with `op_fingerprint`, and the `(sub, request_id)` Request-Idempotency Index backed by linearizable shared storage prevents single-use bypasses across PEP replicas or modified payloads. State transitions MUST be bound to authenticated grant/holder context so unauthenticated probing cannot enumerate grant execution states.

# 7. IANA Considerations

Upon Working Group adoption and publication, the WIMSE Working Group requests the following **pending** IANA registrations via this document (none are currently assigned; pending assignment, implementations MUST use the `urn:ietf:params:wimse:error:*` identifiers defined in Section 3.6 rather than ad-hoc aliases):

1. **HTTP Field Name Registry ([RFC9110], Section 16.3):**

   * Field Name: `WIMSE-Delegation-Chain`

   * Status: Pending Permanent Registration

   * Change Controller: IETF (WIMSE Working Group)

   * Reference: Section 2.3 of this document

2. **IETF URN `params` Sub-namespace Registry ([RFC3553], Section 4, IETF Review):**

   * **Registry Name:** `wimse` (under `urn:ietf:params:`) — defines the `urn:ietf:params:wimse:error` sub-namespace for profile error identifiers (`urn:ietf:params:wimse:error:<hyphenated-reason-code>`).

   * **Specification:** This document (Section 3.6).

   * **Repository:** https://www.iana.org/assignments/params/

   * **Index Value:** A lowercase ASCII string formed from the Section 3.6 `reason_code` by replacing every underscore (`_`) with a hyphen (`-`), preserving all lowercase letters and digits verbatim, and omitting any leading or trailing punctuation (e.g., `scope_widened` becomes `urn:ietf:params:wimse:error:scope-widened`, `invalid_delegation_chain` becomes `urn:ietf:params:wimse:error:invalid-delegation-chain`). No numeric index value is assigned.

3. **JSON Web Token (JWT) Claims Registry:**

   * Claim Name: `allow_redelegation`

   * Claim Description: Boolean indicating whether the holder may derive a child delegation token (default `false` if omitted).

   * Change Controller: IETF (WIMSE Working Group)

   * Reference: Section 2.2 of this document

Claims `del_depth`, `del_max_depth`, and `par_hash` are **not** requested for registration by this profile to avoid duplicate registry entries. Single-entry ownership for those claims is being coordinated upstream between [I-D.asor-wimse-agent-delegation-chain] (`-04`) and [I-D.niyikiza-oauth-attenuating-agent-tokens] (`-02`).

# 8. References

## 8.1. Normative References

* [RFC2119] Bradner, S., "Key words for use in RFCs to Indicate Requirement Levels", BCP 14, RFC 2119, DOI 10.17487/RFC2119, March 1997, https://www.rfc-editor.org/info/rfc2119.

* [RFC3553] Mealling, M., Masinter, L., Hardie, T., and G. Klyne, "An IETF URN Sub-namespace for Registered Protocol Parameters", BCP 73, RFC 3553, DOI 10.17487/RFC3553, June 2003, https://www.rfc-editor.org/info/rfc3553.

* [RFC3986] Berners-Lee, T., Fielding, R., and L. Masinter, "Uniform Resource Identifier (URI): Generic Syntax", STD 66, RFC 3986, DOI 10.17487/RFC3986, January 2005, https://www.rfc-editor.org/info/rfc3986.

* [RFC4648] Josefsson, S., "The Base16, Base32, and Base64 Data Encodings", RFC 4648, DOI 10.17487/RFC4648, October 2006, https://www.rfc-editor.org/info/rfc4648.

* [RFC6901] Bryan, P., Ed., Zyp, K., and M. Nottingham, Ed., "JavaScript Object Notation (JSON) Pointer", RFC 6901, DOI 10.17487/RFC6901, April 2013, https://www.rfc-editor.org/info/rfc6901.

* [RFC7515] Jones, M., Bradley, J., and N. Sakimura, "JSON Web Signature (JWS)", RFC 7515, DOI 10.17487/RFC7515, May 2015, https://www.rfc-editor.org/info/rfc7515.

* [RFC7519] Jones, M., Bradley, J., and N. Sakimura, "JSON Web Token (JWT)", RFC 7519, DOI 10.17487/RFC7519, May 2015, https://www.rfc-editor.org/info/rfc7519.

* [RFC7638] Jones, M. and N. Sakimura, "JSON Web Key (JWK) Thumbprint", RFC 7638, DOI 10.17487/RFC7638, September 2015, https://www.rfc-editor.org/info/rfc7638.

* [RFC7800] Jones, M., Bradley, J., and H. Tschofenig, "Proof-of-Possession Key Semantics for JSON Web Tokens (JWTs)", RFC 7800, DOI 10.17487/RFC7800, April 2016, https://www.rfc-editor.org/info/rfc7800.

* [RFC8174] Leiba, B., "Ambiguity of Uppercase vs Lowercase in RFC 2119 Key Words", BCP 14, RFC 8174, DOI 10.17487/RFC8174, May 2017, https://www.rfc-editor.org/info/rfc8174.

* [RFC8785] Rundgren, A., Jordan, B., and S. Erdtman, "JSON Canonicalization Scheme (JCS)", RFC 8785, DOI 10.17487/RFC8785, June 2020, https://www.rfc-editor.org/info/rfc8785.

* [RFC9110] Fielding, R., Nottingham, M., and J. Reschke, "HTTP Semantics", STD 97, RFC 9110, DOI 10.17487/RFC9110, June 2022, https://www.rfc-editor.org/info/rfc9110.

* [RFC9396] Lodderstedt, T., Richer, J., and B. Campbell, "OAuth 2.0 Rich Authorization Requests", RFC 9396, DOI 10.17487/RFC9396, May 2023, https://www.rfc-editor.org/info/rfc9396.

* [RFC9449] Fett, D., Campbell, B., Tonge, J., Bradley, J., and H. Tschofenig, "OAuth 2.0 Demonstrating Proof-of-Possession (DPoP)", RFC 9449, DOI 10.17487/RFC9449, September 2023, https://www.rfc-editor.org/info/rfc9449.

* [RFC9457] Nottingham, M., Wilde, E., and S. Dalal, "Problem Details for HTTP APIs", RFC 9457, DOI 10.17487/RFC9457, July 2023, https://www.rfc-editor.org/info/rfc9457.

* [RFC9728] Jones, M., Hunt, P., and A. Parecki, "OAuth 2.0 Protected Resource Metadata", RFC 9728, DOI 10.17487/RFC9728, April 2025, https://www.rfc-editor.org/info/rfc9728.

* [MCP] Model Context Protocol Workgroup, "Model Context Protocol Specification", Revision 2026-07-28, July 2026.

## 8.2. Informative References

* [I-D.ietf-wimse-arch] WIMSE Working Group, "Workload Identity in Multi System Environments (WIMSE) Architecture", Work in Progress, draft-ietf-wimse-arch-09, November 2026, https://datatracker.ietf.org/doc/draft-ietf-wimse-arch/.

* [I-D.ietf-wimse-workload-identity-practices] WIMSE Working Group, "Workload Identity Practices", Work in Progress, draft-ietf-wimse-workload-identity-practices-09, November 2026, https://datatracker.ietf.org/doc/draft-ietf-wimse-workload-identity-practices/.

* [I-D.ietf-wimse-workload-creds] WIMSE Working Group, "Workload Identity Credentials", Work in Progress, draft-ietf-wimse-workload-creds, https://datatracker.ietf.org/doc/draft-ietf-wimse-workload-creds/.

* [I-D.ietf-wimse-http-signature] WIMSE Working Group, "HTTP Message Signatures for Workload Identity", Work in Progress, draft-ietf-wimse-http-signature-08, October 2026, https://datatracker.ietf.org/doc/draft-ietf-wimse-http-signature/.

* [I-D.ietf-wimse-aims] WIMSE Working Group, "AI Identity Management System", Work in Progress, draft-ietf-wimse-aims-01, November 2026, https://datatracker.ietf.org/doc/draft-ietf-wimse-aims/.

* [I-D.hulea-wimse-agent-mandate] Hulea, et al., "Agent Mandate", Work in Progress, draft-hulea-wimse-agent-mandate-01, November 2026, https://datatracker.ietf.org/doc/draft-hulea-wimse-agent-mandate/.

* [I-D.reece-wimse-cross-org-delegation] Reece, et al., "Cross-Organization Delegation", Work in Progress, draft-reece-wimse-cross-org-delegation-02, August 2026, https://datatracker.ietf.org/doc/draft-reece-wimse-cross-org-delegation/.

* [I-D.molas-agent-principal-refs] Molas, M., "Chain-Scoped Principal References for Delegated Agent Workloads", Work in Progress, draft-molas-agent-principal-refs, https://datatracker.ietf.org/doc/draft-molas-agent-principal-refs/.

* [I-D.tanase-ain-authoritative-resolution] Tanase, E., "AIN Authoritative Resolution", Work in Progress, draft-tanase-ain-authoritative-resolution-01, https://datatracker.ietf.org/doc/draft-tanase-ain-authoritative-resolution/.

* [I-D.asor-wimse-agent-delegation-chain] Asor, R., "Verifiable Attenuated Delegation for AI Agent Chains", Work in Progress, Internet-Draft, draft-asor-wimse-agent-delegation-chain-04, https://datatracker.ietf.org/doc/html/draft-asor-wimse-agent-delegation-chain-04.

* [I-D.niyikiza-oauth-attenuating-agent-tokens] Niyikiza, N. A., "Attenuating Authorization Tokens for Agentic Delegation Chains", Work in Progress, Internet-Draft, draft-niyikiza-oauth-attenuating-agent-tokens-02, https://datatracker.ietf.org/doc/html/draft-niyikiza-oauth-attenuating-agent-tokens-02.

* [I-D.gilda-audit-agent-audit-record] Gilda, et al., "Agent Audit Record Format", Work in Progress, draft-gilda-audit-agent-audit-record, https://datatracker.ietf.org/doc/draft-gilda-audit-agent-audit-record/.

* [EMILIA] Schrock, I., "EMILIA Protocol: Execution Management, Idempotency, and Lifecycle Interoperability for Agents", Work in Progress, 2026.

# Appendix A. Changes from -00 to -01

* Narrowed scope (Section 1.2) to HTTP and MCP Streamable HTTP transports to match Section 2.3.

* Defined `WIMSE-Delegation-Chain` wire format (Section 2.3): strict UTF-8 JSON array encoded as unpadded `base64url`, inner JWS strict UTF-8 RFC 8259 duplicate-key rejection (noting the distinction from `asor-04` JCS canonicalization), byte-for-byte leaf equality with `Authorization: DPoP`, relay forwarding vs. redelegating issuer append rule, empty/duplicate/malformed header rejection (400), fixed 16 KB limit (431), `Idempotency-Key` / `action_id` syntactic and missing-field rules, and first-failure-wins validation order (with Step 4 leaf-authority request authorization).

* Unified Section 2.2 claim mapping with `draft-asor-wimse-agent-delegation-chain-04`: `sub` equality (`grant_replayed` on mismatch), `client_id`, `cnf.jwk` / `cnf.jkt` thumbprint derivation ([RFC7638] / [RFC7800]), `par_hash`, pinned profile-local `del_max_depth` semantics (maximum chain length, required on every child, explicit upstream alignment note), aligned the authority mapping table with `-04`'s `prefix`, `max`, and `one_of` constraint vocabulary, and added explicit fail-closed compatibility rules (`unsupported_authorization_detail`, `unsupported_constraint`, and `unsafe_constraint_translation` for `path_prefix`).

* Tightened Section 3.2 `path_prefix` rules with explicit `norm(p)` trailing-slash stripping and segment-boundary subset comparison (`/org/a` permits `/org/a`, `/org/a/`, `/org/a/b`; rejects `/org/ab`), and added normative Section 3.2.1 requiring leaf-token request authorization (`entry.scopes`, `entry.constraints.path_prefix`, `entry.constraints.max_amount`, `entry.constraints.allowed_resources`) with `action_unauthorized` (403) and an open question inviting reviewer feedback on default scope derivation and RFC 6901 JSON Pointer [RFC6901] field-binding manifests.

* Tightened Section 3.3 child issuer rule to a single deterministic binding against the parent confirmation key (`cnf.jwk` / `cnf.jkt`), removing the `DT_{i-1}.sub` fallback.

* Aligned token self-validity and clock-skew prose with the strict `<= current_time + clock_skew_secs` inequalities (Section 3.2), added boundary test `POS-05` and tightened `NEG-09a` / `NEG-09b` (Section 5).

* Added atomic `(sub, request_id)` Request-Idempotency Index with retention/purge deadline and deterministic Step 6 lifecycle check order in Section 3.4 resolving overlaps between `sub`/`cnf.jkt` Step 2 vs. Step 6 failures, `jti` reuse with changed `request_id`, and fresh `jti` with changed `op_fingerprint` on `COMMITTED` actions; added explicit purge-deadline formula, fingerprint edge cases (absent body, invalid `%` escapes, non-ASCII query bytes, proxy origin), and three validated SHA-256 test vectors.

* Moved the ASIN-HHC non-WIMSE worked example (`NEG-14`) and its 3 documented residual schema errors out of the normative matrix into informative Appendix C.

* **Informative Alignment Note:** This `-01` revision tracks the published `draft-asor-wimse-agent-delegation-chain-04` baseline; any future step-8 accounting outcome codes will be reconciled in a subsequent revision once an updated upstream draft is posted to Datatracker.

* Added native `authorization_details.type` fail-closed handling (Section 2.2) with conformance case `NEG-21`, added `POS-06` and `NEG-22a`–`NEG-22d` for leaf-authority request authorization, split `NEG-10c`/`NEG-10e` and fixed `NEG-12b` to return single HTTP statuses matching Section 3.6, normalized Section 5.2 conformance matrix numbering (`NEG-09a`–`NEG-09d`, `NEG-10a`–`NEG-10e`, `NEG-12a`–`NEG-12b`, and informative `NEG-14` cross-reference), synced `NEG-08` to `invalid_issuer`, completed the RFC 3553 Section 4 URN registration template in Section 7, and updated `draft-asor-wimse-agent-delegation-chain-04` and `draft-niyikiza-oauth-attenuating-agent-tokens-02` titles and author attributions in Section 8.2.

# Appendix B. Implementation Status

* **Citadel Protocol Reference Verifier**: Reference implementation demonstrating PEP delegation chain validation, monotonic attenuation checking, and DPoP cryptographic binding verification. Its conformance branch runs automated CI verification against the profile's positive and negative test vectors.

* **EMILIA Protocol Reference Engine**: Reference implementation implementing two-tier operation/action idempotency tracking, post-dispatch lost-response recovery, and authoritative pre-call non-execution provider reconciliation.

# Appendix C. Non-WIMSE Receiver Observation Worked Example (ASIN-HHC, NEG-14)

ASIN-HHC is not a WIMSE implementation and claims no WIMSE conformance or interoperability. This informative appendix documents the `NEG-14` gap mapping worked example (QUEST-004 claim #2 settlement, ASIN-HHC ledger seq 807) against `conformance/schema/fixture.schema.json`.

* **`receiver_observation` validation (0 errors):** Using `protected_receiver_id`, `coverage_complete: false`, `non_wimse_source: true`, `arrivals_observed_count: 1`, and `unsuppliable_fields: [denied_at_unix, reason_code, observation_deadline_unix, arrival_log_digest]`, the sub-schema validates cleanly and grades honestly as **`unverified`** (not `refuted`, and not `supported` due to incomplete path coverage: `observed_paths [direct]` vs. `required_paths [direct, retry]`).

* **`arrival_log_digest` vantage note:** Retains the sender-side ledger digest labeled wrong-vantage and counted in `unsuppliable_fields` because a receiver-vantage arrival log digest does not exist in the source record.

* **Three intentional residual full-fixture schema errors (outside `receiver_observation`):**

  1. `grant_chain` (`minItems: 1`): No WIMSE grant chain exists in the source system.

  2. `trust_anchors.max_status_age_secs` (`null`): No revocation status artifacts exist in the source system.

  3. `trust_anchors.clock_skew_secs` (`null`): No token validity windows exist in the source system.

# Acknowledgements

The author wishes to thank Iman Schrock, Songbo Bu, J S He, Jiahui Miao, Marc Miro i Rierola, Rafael Asor, Abisheak P, Yunpeng, Ravindra Annam, Elena Tanase, Pavan Kumar Dubasi, Dick Brooks, and Dennis Christie (ASIN-HHC) for their reviews, worked examples, and technical contributions.

# Author's Address

Theo Ezell
Organization: Ezell Applied Intelligence
URI: https://webmethodman.com
Email: theo.ezell@gmail.com

Mikhail Sergeev
Organization: Independent Researcher
URI: https://orcid.org/0009-0001-6443-855X
Email: mikhailsergeev369@gmail.com