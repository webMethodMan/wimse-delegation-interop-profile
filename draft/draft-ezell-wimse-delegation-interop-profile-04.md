---
coding: utf-8
title: Interoperability Profile for Cross-Runtime Agentic Delegation and Execution Provenance
abbrev: WIMSE Delegation Interop Profile
docname: draft-ezell-wimse-delegation-interop-profile-03
category: info
ipr: trust200902
submissionType: IETF
stand_alone: yes
pi:
  toc: yes
  sortrefs: yes
  symrefs: yes
  comments: yes
  docmapping: yes

author:
  - ins: T. Ezell
    name: Theo Ezell
    org: Ezell Applied Intelligence
    email: theo.ezell@gmail.com
    uri: https://webmethodman.com
  - ins: M. Sergeev
    name: Mikhail Sergeev
    org: Independent Researcher
    email: mikhailsergeev369@gmail.com

normative:
  RFC2119:
  RFC3553:
  RFC3986:
  RFC4648:
  RFC6901:
  RFC7515:
  RFC7519:
  RFC7638:
  RFC7800:
  RFC8174:
  RFC8785:
  RFC9110:
  RFC9396:
  RFC9449:
  RFC9457:
  RFC9728:
  RFC10100:
  MCP:
    title: Model Context Protocol Specification (Revision 2026-07-28)
    author:
      - org: Model Context Protocol Workgroup
    date: 2026-07

informative:
  I-D.ietf-wimse-arch:
  I-D.ietf-wimse-workload-identity-practices:
  I-D.ietf-wimse-workload-creds:
  I-D.ietf-wimse-http-signature:
  I-D.ietf-wimse-aims:
  I-D.hulea-wimse-agent-mandate:
  I-D.reece-wimse-cross-org-delegation:
  I-D.molas-agent-principal-refs:
  I-D.tanase-ain-authoritative-resolution:
  I-D.asor-wimse-agent-delegation-chain:
  I-D.niyikiza-oauth-attenuating-agent-tokens:
  I-D.gilda-audit-agent-audit-record:
  EMILIA:
    title: "EMILIA Protocol: Execution Management, Idempotency, and Lifecycle Interoperability for Agents"
    author:
      - ins: I. Schrock
        name: Iman Schrock
    date: 2026

--- abstract

Autonomous and semi-autonomous AI agent workflows increasingly span
multiple execution runtimes, tool servers, and trust boundaries.
Delegation across these hops introduces security and operational
hazards when identity, scope attenuation, proof-of-possession, replay
protection, revocation state, and execution provenance are enforced
inconsistently or interpreted differently by inline policy gates and
downstream audit systems.

This document defines a concrete, deterministic HTTP and JSON
interoperability profile for cross-runtime agentic delegation and
execution provenance over Workload Identity in Multi-System
Environments (WIMSE) and OAuth 2.0 / DPoP mechanisms. It establishes
canonical claim and header conventions, fail-closed verification rules,
single-use grant lifecycle state handling (including lost-response
retry ambiguity), structured audit record correlation, and a baseline
conformance test matrix.

--- middle

# Introduction

Multi-agent and tool-augmented systems increasingly delegate tasks
across heterogeneous runtimes: an orchestrator invokes a specialized
sub-agent, which calls a Model Context Protocol (MCP) server or
Agent-to-Agent (A2A) endpoint, which in turn accesses downstream APIs,
databases, or industrial control gateways. Unlike single-hop
human-initiated web sessions, delegated agent chains multiply the
surface for confused-deputy escalation, replay, stale revocation, and
ambiguous execution outcomes.

This profile builds upon the WIMSE architecture
{{I-D.ietf-wimse-arch}}, workload identity best practices
{{I-D.ietf-wimse-workload-identity-practices}}, workload credential
formats {{I-D.ietf-wimse-workload-creds}}, and HTTP signature
mechanisms {{I-D.ietf-wimse-http-signature}}.

## Problem Statement

Existing identity and authorization specifications establish core
building blocks for workload identity, OAuth token exchange, and
sender-constrained tokens, yet deployers face interoperability gaps
when combining them across runtimes:

* Scope and capability attenuation is frequently checked ad hoc or
  omitted on intermediate hops.

* Signer identity (the entity that minted or forwarded a token) is
  conflated with holder identity (the runtime authorized to exercise
  it). While step 7 of {{I-D.asor-wimse-agent-delegation-chain}}
  specifies fail-closed verification rules for delegation chain
  validation (and step 8 specifies action authorization rather than
  only wire-level syntax), cross-runtime deployments still require a
  single deterministic profile mapping those rules onto HTTP status
  codes, Problem Details error types, and revocation freshness bounds.

* Single-use grant enforcement often treats every repeat presentation
  identically, failing to distinguish a malicious or erroneous replay
  of a committed grant from a retry occurring while an earlier
  worker's response was lost or is still in flight.

* Inline policy decision points and downstream audit logs lack a
  shared, cryptographically verifiable correlation identifier tying
  each grant chain hop to its actual execution outcome.

## Scope and Non-Goals

This profile specifies normative interoperability requirements for
delegation tokens, proof-of-possession binding, single-use grant state
transitions, error signaling, and audit correlation across HTTP and
MCP Streamable HTTP transports.

This document does not define a new cryptographic cipher suite, replace
OAuth 2.0 or DPoP, or mandate a specific ledger or storage engine.

## Terminology and Conventions

The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT",
"SHOULD", "SHOULD NOT", "RECOMMENDED", "NOT RECOMMENDED", "MAY", and
"OPTIONAL" in this document are to be interpreted as described in
BCP 14 {{RFC2119}} {{RFC8174}} when, and only when, they appear in
all capitals, as shown here.

Additional terms used in this specification:

* **Delegation Grant**: A signed JWT {{RFC7519}} / JWS {{RFC7515}}
  assertion conveying delegated authority from a principal or upstream
  workload to a downstream workload subject to attenuation and
  lifetime bounds.

* **Trust Domain Authority (TDA)**: The authority issuing or anchoring
  workload identities and delegation trust roots within a trust
  domain.

* **Policy Enforcement Point (PEP)**: An inline gate (such as an API
  gateway, MCP proxy, or tool server guard) that validates a
  delegation chain and request binding prior to execution.

* **Grant Identifier (`jti`)**: A unique identifier for a grant token
  or assertion used for tracking, revocation, and single-use
  enforcement.

# Architectural Model

## Trust Domains and Roles

A cross-runtime delegation flow involves:

* **Initiator / Principal Context**: The human user, policy engine,
  or root workload originating the task.

* **Delegating and Receiving Runtimes**: Intermediate agents or
  services that verify incoming grants, optionally attenuate
  authority, bind proof-of-possession, and forward requests (see also
  {{I-D.ietf-wimse-aims}}, {{I-D.hulea-wimse-agent-mandate}}, and
  {{I-D.reece-wimse-cross-org-delegation}}).

* **Target Resource / Tool Server**: The endpoint executing the
  requested operation after PEP verification.

* **Audit / Provenance Collector**: A downstream sink recording grant
  chain metadata, PEP decisions, and execution outcomes.

**Trust-Plane / Enforcement-Plane Split:** This profile operates
within the enforcement plane and assumes trust-plane establishment
(issuer discovery, key distribution, and authoritative resolution)
is handled prior to or alongside inline verification. See Sections
10.1.1, 10.5, 10.7, 10.9, and 10.10 of
{{I-D.tanase-ain-authoritative-resolution}} for related discussion of
separating authoritative trust-plane resolution from runtime policy
enforcement.

## Canonical Delegation Chain Representation and Claim Mapping

To align cleanly with {{I-D.asor-wimse-agent-delegation-chain}}, each
delegation token (`DT_i`, a compact JWS {{RFC7515}} carrying a JWT
payload {{RFC7519}}) separates the invariant principal from the
acting workload at each hop:

* **Principal Subject (`sub`)**: Invariant identifier of the
  originating principal across the entire chain. Derived tokens MUST
  satisfy byte-for-byte equality (`DT_i.sub == DT_0.sub`). Any `sub`
  mismatch across hops in the chain fails closed with HTTP 403
  Forbidden (`grant_replayed`). In the root token (`DT_0`), `DT_0.sub`
  MAY use a chain-scoped principal reference resolvable only by the
  `DT_0` issuer {{I-D.molas-agent-principal-refs}}.

* **Acting Workload (`client_id`)**: Identifier of the specific agent
  or workload authorized to exercise `DT_i` at hop `i`.

* **Issuer (`iss`)**: Authority that minted and signed `DT_i`.

* **Grant Identifier (`jti`) and Validity Window (`iat`, `nbf`,
  `exp`)**: Unique identifier and Unix epoch validity bounds for
  `DT_i`.

* **Confirmation Key (`cnf`)**: Holder proof-of-possession key claim
  {{RFC7800}}. When an upstream token carries `cnf.jwk`, the PEP
  computes its RFC 7638 JWK SHA-256 thumbprint (unpadded `base64url`)
  {{RFC7638}} to derive `cnf.jkt`. If both `cnf.jwk` and `cnf.jkt`
  are present, they MUST agree byte-for-byte; otherwise fail closed
  with HTTP 401 Unauthorized (`invalid_dpop`).

* **Parent Linkage (`par_hash`)**: Unpadded
  `base64url(SHA-256(ASCII(JWS Signing Input)))` of the immediate
  parent token `DT_{i-1}` (matching
  {{I-D.asor-wimse-agent-delegation-chain}}). Required for every
  child token `DT_i` (`i > 0`); MUST be omitted on the root token
  `DT_0`. Legacy references to `parent_hash` in earlier revisions map
  1:1 to `par_hash`.

* **Depth Bounds (`del_depth`, `del_max_depth`)**: Within this
  profile, `del_max_depth` is a strictly positive integer (`>= 1`)
  representing the **maximum chain length** (total number of tokens
  in the chain, including `DT_0`). `DT_0` has `del_depth = 0`, and
  **every** derived child token `DT_i` (`i > 0`) **MUST** explicitly
  carry both `del_depth` and `del_max_depth`, satisfying
  `DT_i.del_depth == DT_{i-1}.del_depth + 1` and
  `DT_i.del_max_depth <= DT_{i-1}.del_max_depth`. Omission of either
  claim on any token fails closed with HTTP 403 Forbidden
  (`depth_exceeded`). Every token (including the leaf) MUST satisfy
  **`del_depth < del_max_depth`**. Remaining child hops equal
  `del_max_depth - del_depth - 1` (e.g., `del_max_depth = 1` permits
  only `DT_0` at `del_depth = 0` and rejects any child at
  `del_depth = 1`).

  * *Upstream Alignment Note:*
    {{I-D.asor-wimse-agent-delegation-chain}} and
    {{I-D.niyikiza-oauth-attenuating-agent-tokens}} define
    `del_max_depth` semantics differently, and `asor-04` defers shared
    claim registration to `niyikiza-02`. Until those drafts reconcile
    the definition, implementations translating between profiles MUST
    NOT assume numeric equivalence without explicit conversion.

* **Redelegation Flag (`allow_redelegation`)**: Profile extension
  boolean claim controlling whether a workload MAY mint a child token
  from `DT_i`. If omitted, implementations MUST treat
  `allow_redelegation` as `false` (fail closed). (See IANA
  Considerations regarding registration.)

* **Structured Authority (`authorization_details` {{RFC9396}})**:
  This profile defines a **profile-local representation** using a
  JSON array of `{type, scopes, constraints}` objects with keyed
  constraint objects (`path_prefix`, `max_amount`, `allowed_resources`)
  to support general HTTP and MCP resource delegation. By contrast,
  {{I-D.asor-wimse-agent-delegation-chain}} (Sections 4 and 10)
  specifies a single `agent_delegation` detail entry whose
  constraints are encoded as objects containing `key` plus a member
  named for the constraint type (`prefix`, `max`, `one_of`). The
  table below documents the structural correspondence:

| Field | `asor-04` Encoding | Rule |
| :--- | :--- | :--- |
| `type` | `"agent_delegation"` | Single detail in `-04` |
| `scopes` | `"scopes": [...]` | Set subset; no dupes |
| `path_prefix` | `{"key":"path_prefix","prefix":p}` | `/` segment match |
| `max_amount` | `{"key":"max_amount","max":n}` | `>= 0` and `<=` parent |
| `allowed_resources` | `{"key":"allowed_resources","one_of":a}` | Set subset; no dupes |

* **Non-Translatable / Fail-Closed Rules (Compatibility Mode):** When
  translating between this profile and
  {{I-D.asor-wimse-agent-delegation-chain}}, implementations MUST
  fail closed rather than silently dropping or broadening authority:

  * **Multiple or unsupported detail types:** An
    `authorization_details` array containing more than one entry or
    any detail whose `type` is not `"agent_delegation"` MUST fail
    closed with HTTP 400 Bad Request
    (`unsupported_authorization_detail`). Never drop extra detail
    entries during translation.

  * **`path_prefix` widening protection:** Translating a profile
    `path_prefix` into Asor `-04`'s plain string `prefix` is
    **forbidden** unless the target verifier explicitly enforces `/`
    segment-boundary matching (or the normalized `path_prefix` ends
    with a trailing `/` and no adjacent-path ambiguity exists). If
    the target verifier cannot enforce segment-boundary matching,
    translation MUST fail closed with HTTP 403 Forbidden
    (`unsafe_constraint_translation`) rather than broadening `/org/a`
    to match `/org/ab`.

  * **Unsupported scope values or constraint keys:** Any unrecognized
    scope token or constraint key without a defined mapping MUST fail
    closed with HTTP 400 Bad Request (`unsupported_constraint`).

  * **Accepted `authorization_details.type` Values (Native
    Evaluation):** A native profile PEP MUST accept only
    `authorization_details` entries whose `type` is explicitly
    supported and implemented by that PEP (for this profile baseline,
    `"agent_delegation"`). If a delegation token contains **any**
    `authorization_details` entry with a `type` whose semantics the
    PEP does not implement (even when parent and child `type` values
    match), the PEP MUST fail closed with HTTP 400 Bad Request
    (`unsupported_authorization_detail`) rather than falling back to
    string-equality attenuation.

## Wire Format and HTTP Header Binding (`WIMSE-Delegation-Chain`)

Implementations transporting a delegation chain over HTTP or MCP
Streamable HTTP MUST encode the chain in the `WIMSE-Delegation-Chain`
HTTP header field as a strict UTF-8 JSON array of compact JWS
{{RFC7515}} strings, encoded using unpadded `base64url` ({{RFC4648}},
Section 5).

A PEP MUST reject expired grants (`exp` past current time within configured skew) with HTTP 401 Unauthorized.

These rules refine the revocation check in step 7 of Section 6 of
{{I-D.asor-wimse-agent-delegation-chain}}. For each referenced
status list the PEP MUST validate the signature, required claims,
list URI binding and key authority under the current trust policy.

When a delegation token refers to a Token Status List (TSL) via
`status.status_list`, the PEP MUST apply Section 8.3 of {{RFC10100}}
to both retrieved and cached lists. Validate the delegation token
before checking its status. Check the reference (Section 6.2 of
{{RFC10100}}), the list token and all claims present as specified
in Section 5 of {{RFC10100}}, including the binding of the list
subject to the referenced URI. The index MUST be within the decoded
list. No status value can be inferred from a list that fails
validation. The ordering rule below uses authenticated
issuer, URI and issuance metadata only to exclude an older list.
It does not make an expired list or a missing entry usable.

* For each list, the PEP MUST apply the time limits in Section 3.5.
  Apply the ordering rule below even when a list within the
  future-clock tolerance fails a time limit for use.
* For the same trusted Status Issuer and list URI, a later `iat` within the allowed future-clock tolerance supersedes an earlier one once signature, required claims, URI binding and key authority have been validated. The PEP MUST apply this ordering even if the newer list has expired or lacks the requested index. Expiry or eviction MUST NOT reinstate the earlier list. Key rotation alone does not change the Status Issuer. Equal `iat` values and retrieval order do not establish precedence. If usable entries disagree and no trusted rule orders them, status is unknown.
* While relying on a list the PEP MUST retain the Status Issuer, URI and `iat` of each discarded token that counts for ordering. A pre-restart or transferred cached token MUST be excluded unless accompanied by the complete record for that scope as of restart or transfer, including an explicit empty record when nothing was discarded. This applies on first use of a transferred token, too.
* If no usable candidate remains, the PEP MUST attempt retrieval from a trusted URI within the decision deadline. A previous attempt for that URI in this check counts. A prohibited or unavailable path counts as failure. A successful response MUST be evaluated under the same rules.
* A selected `VALID` entry satisfies only that status check. The PEP MUST deny if any applicable status is revoked or unknown. The first such finding in root-to-leaf order determines the ASOR status name. The profile selects the HTTP response as follows. The response MUST NOT identify the hop.
* If a current, authoritative assertion establishes revocation at any hop (including an applicable `INVALID` or `SUSPENDED` entry, whether cached or refreshed), the PEP MUST return HTTP 401 Unauthorized with a DPoP `invalid_token` challenge [RFC9449] and record `outcome_class = policy` and `reason_code = revoked`. It MUST NOT record suspension as permanent revocation. An expired suspension does not establish current suspension.

When the party accountable for the root workload changes, every root token (DT_0) issued under the previous party MUST be revoked, even if sub is unchanged. Revoking only known descendant tokens is not sufficient, because other descendants may exist. Authority under the new party is conveyed by newly issued chains. Old chains can still be accepted until the revocation reaches the PEP, bounded by status freshness limits.
* If status remains unknown and no current revocation has been established, the PEP MUST fail closed with HTTP 503 Service Unavailable and `outcome_class = availability`. The PEP MUST use `status_unknown` for incomplete ordering history, an excluded older token with no usable successor, unordered conflicting usable values or an unmapped value. Otherwise the PEP MUST use `revocation_unreachable` for a required lookup blocked by unreachability or timeout, `revocation_stale` for a missed freshness deadline without a usable replacement, and `status_unknown` for any other unresolved status. Record the retrieval outcome separately. These reason codes are profile diagnostics for the ASOR `status_unknown` outcome.

* **Inner JWS JSON Parsing:** Both the protected header JSON and the
  payload JSON inside each compact JWS `DT_i` MUST be valid strict
  UTF-8 JSON (RFC 8259) with **no duplicate member names**.
  Implementations MUST reject duplicate keys, trailing commas,
  comments, or unpaired UTF-16 surrogates with HTTP 400 Bad Request
  (`invalid_delegation_chain`). *(Profile-specific rule: unlike
  {{I-D.asor-wimse-agent-delegation-chain}}, which additionally
  requires byte-for-byte RFC 8785 JCS serialization and numeric
  restrictions inside JWS payloads, this profile checks strict UTF-8
  RFC 8259 syntax and duplicate-key rejection rather than
  re-serializing JWS bodies to JCS. Implementations operating in
  `asor-04` strict-canonical mode MUST apply RFC 8785 JCS
  verification as well.)*

* **Ordering and Leaf Equality:** Element `0` MUST be the root
  delegation token (`DT_0`), and each subsequent element `i`
  (`1 <= i < n`) MUST be a child token directly derived from element
  `i - 1`. The final element (`DT_{n-1}`) MUST be **byte-for-byte
  identical** to the token presented in the
  `Authorization: DPoP <token>` header so DPoP `ath` binding covers
  the exact leaf of the verified chain.

* **Forwarding vs. Redelegation:** Transparent intermediaries and
  relays MUST forward the exact `WIMSE-Delegation-Chain` header
  string received from upstream without re-encoding or reordering
  elements. A **redelegating issuer** that mints a new child token
  `DT_n` MUST decode the upstream array, append `DT_n` without
  altering any prior element `DT_0 .. DT_{n-1}`, and re-encode the
  resulting array as unpadded `base64url`.

* **Duplicate, Empty, Missing, and Malformed Headers:** Exactly one
  `WIMSE-Delegation-Chain` header field MUST be present. Missing
  headers, duplicate header fields, invalid `base64url`, invalid
  UTF-8, non-array JSON, **empty chain arrays (`[]`)**, duplicate
  array entries (identical JWS strings within the header array), or
  non-string array entries MUST fail closed with HTTP 400 Bad Request
  (`urn:ietf:params:wimse:error:invalid-delegation-chain`). Duplicate
  entries inside a token's `scopes` or `allowed_resources` arrays are
  evaluated during Step 3 semantic validation.

* **`Idempotency-Key` (`request_id`) and `action_id` Requirements:**
  On mutating or protected calls requiring idempotency:

  * `Idempotency-Key` MUST be a single HTTP header carrying a
    non-empty ASCII token (`1-128` characters matching
    `[A-Za-z0-9._:-]`). Missing `Idempotency-Key` MUST fail closed
    with HTTP 400 Bad Request
    (`urn:ietf:params:wimse:error:missing-idempotency-key`); duplicate
    headers or malformed syntax MUST fail closed with HTTP 400 Bad
    Request (`urn:ietf:params:wimse:error:invalid-delegation-chain`).

  * `action_id` (in the JSON request body) MUST be a non-empty UTF-8
    string (`1-128` characters, no leading or trailing whitespace).
    Missing `action_id` on calls requiring action idempotency MUST
    fail closed with HTTP 400 Bad Request
    (`urn:ietf:params:wimse:error:missing-action-id`). Conflicting
    `action_id` values against an existing lifecycle record return
    HTTP 403 Forbidden (`grant_replayed`) for the same `jti` or HTTP
    409 Conflict (`action_conflict`) for a fresh `jti`.

* **Fixed Maximum Header Size:** Receivers MUST enforce a maximum
  serialized `WIMSE-Delegation-Chain` field value length of **16,384
  bytes (16 KB)**. Values exceeding 16,384 bytes MUST fail closed
  with HTTP 431 Request Header Fields Too Large
  (`urn:ietf:params:wimse:error:header-too-large`) rather than
  truncating or dropping headers.

* **Validation Order (First Failure Wins):** A PEP receiving a
  request MUST execute checks in the following order, and the **first
  failing check** determines the HTTP status, Problem Details
  response ({{RFC9457}}), and audit classification:

  1. Presence, uniqueness, and 16 KB size check of
     `WIMSE-Delegation-Chain`, followed by strict `base64url`, UTF-8,
     non-empty JSON array parsing (including duplicate array entry
     rejection and inner JWS JSON checks), and `Idempotency-Key` /
     `action_id` syntactic checks.

  2. Leaf token byte-for-byte equality between `DT_{n-1}` and
     `Authorization: DPoP <token>`, plus DPoP proof signature, `htm`,
     `htu`, `ath`, and leaf `cnf.jkt` binding.

  3. Chain authorization and continuity: parent-holder-to-child-issuer
     key and `iss` binding, `par_hash` linkage, `sub` equality, token
     self-validity and parent-child `iat`/`nbf`/`exp` lifetime bounds,
     `iss` trust roots, `aud`, `del_depth`/`del_max_depth`,
     `allow_redelegation`, and monotonic `authorization_details`
     attenuation (including duplicate `scopes`/`allowed_resources`
     rejection and fail-closed translation checks).

  4. **Leaf-token request authorization (action check):** Match the
     incoming HTTP/MCP request against at least one supported
     `authorization_details` entry in the leaf token `DT_{n-1}`
     (`scopes`, `path_prefix`, `max_amount`, `allowed_resources`).
     Any out-of-bounds, missing, or ambiguous request attribute fails
     closed with HTTP 403 Forbidden (`action_unauthorized`).

  5. Revocation status freshness and revocation check.

  6. Single-use grant redemption and action idempotency state machine.

### Example Request

~~~
POST /mcp/tools/write HTTP/1.1
Host: mcp.example.org
Content-Type: application/json
Authorization: DPoP <leaf-grant-token>
DPoP: <dpop-proof-jwt>
WIMSE-Delegation-Chain: <base64url JSON array [DT_0, DT_1]>
Idempotency-Key: req-9f8e7d6c

{
  "action_id": "act-001",
  "params": {
    "path": "/org/project-alpha/docs",
    "amount": 25,
    "resource_id": "res-42"
  }
}
~~~

### Example Error Response (RFC 9457 Problem Details)

~~~
HTTP/1.1 403 Forbidden
Content-Type: application/problem+json

{
  "type": "urn:ietf:params:wimse:error:scope-widened",
  "title": "Monotonic Attenuation Violation",
  "status": 403,
  "detail": "Child token requests scope beyond parent grant.",
  "reason_code": "scope_widened",
  "outcome_class": "policy",
  "correlation_id": "corr-1234abcd"
}
~~~

# Interoperability Profile Requirements

## Audience and Binding Enforcement

A PEP MUST verify that the target resource server is an intended
audience (`aud`) of the presented leaf grant and MUST fail closed
with HTTP 403 Forbidden (`invalid_audience`) if audience validation
fails.

## Monotonic Attenuation, Lifetime Bounds, and Redelegation Bounds

When validating each token `DT_i` and derived child relationship
(`DT_i` from `DT_{i-1}`, `i > 0`):

* **Token Self-Validity and PEP Clock Checks:** On every token `DT_i`
  in the chain:

  * `exp > iat` MUST hold; if `nbf` is present, `exp > nbf` MUST hold.

  * A token is accepted for use when
    `iat <= current_time + clock_skew_secs` and (if `nbf` is present)
    `nbf <= current_time + clock_skew_secs`, meaning tokens dated up
    to `clock_skew_secs` in the future are accepted to tolerate clock
    drift. If `nbf` is omitted, no separate `nbf` check applies
    beyond `iat`. Values strictly greater than
    `current_time + clock_skew_secs` MUST fail closed with HTTP 401
    Unauthorized (`token_not_yet_valid`).

  * `current_time < exp + clock_skew_secs` MUST hold; expired tokens
    fail closed with HTTP 401 Unauthorized (`token_expired`).

* **Parent-Child Lifetime Bounds (for every hop `i > 0`):**

  * `DT_i.iat >= DT_{i-1}.iat` (strictly no pre-dating the parent
    token).

  * If both `DT_i` and `DT_{i-1}` carry `nbf`,
    `DT_i.nbf >= DT_{i-1}.nbf`.

  * `DT_i.exp <= DT_{i-1}.exp`.
    Any violation of these parent-child bounds MUST be rejected with
    HTTP 403 Forbidden (`validity_widened`).

* **Monotonic Authority Attenuation:** The child's permitted
  `authorization_details` {{RFC9396}} (`type`, `scopes`,
  `constraints`) MUST be a strict or equal subset of the parent's
  permitted authority. Widening scope or adding ungranted
  capabilities MUST be rejected with HTTP 403 Forbidden
  (`scope_widened`).

* **Closed Constraint Registry and Deterministic Subset Rules:** A
  child's `authorization_details` array is a valid attenuation of its
  parent's array if and only if every object `C` in the child matches
  at least one object `P` in the parent such that:

  * `C.type == P.type` (exact string match).

  * `C.scopes` and `P.scopes` are JSON arrays treated as sets;
    duplicate entries MUST be rejected with HTTP 403 Forbidden
    (`scope_widened`). Every string in `C.scopes` MUST appear in
    `P.scopes`.

  * **Closed constraint keys:** This profile defines three normative
    constraint keys (mapped to `asor-04`):

    * `path_prefix` (JSON string): Must begin with `/` and contain no
      empty path segments (`//` MUST be **rejected**, not collapsed),
      no `.` or `..` segments, and no percent-encoded slashes (`%2F`
      / `%2f`) or percent-encoded dots (`%2E` / `%2e`). For
      comparison, define `norm(p)` by stripping a single trailing `/`
      unless `p == "/"` (so `norm("/org/a") == norm("/org/a/") ==
      "/org/a"` and `norm("/") == "/"`). A child prefix `C` is a
      valid attenuation of parent prefix `P` **if and only if**
      either:

      * `norm(P) == "/"` (root permits any valid child prefix), **or**

      * `norm(C) == norm(P)` (equal prefix), **or**

      * `norm(C)` begins with `norm(P) + "/"` (strict
        segment-boundary descendant).
        Trailing slashes are otherwise ignored for segment-boundary
        matching, so `P = "/org/a"` permits `C = "/org/a"`,
        `C = "/org/a/"`, and `C = "/org/a/b"` (**valid**), and **MUST
        reject** `C = "/org/ab"` (**invalid**, fails closed with HTTP
        403 Forbidden / `scope_widened`). Any syntax or subset
        violation fails closed with HTTP 403 Forbidden
        (`scope_widened`).

    * `max_amount` (JSON number):
      `C.constraints.max_amount <= P.constraints.max_amount`.

    * `allowed_resources` (JSON array of strings, duplicates rejected
      with HTTP 403 Forbidden / `scope_widened`): Treated as a set;
      `C.constraints.allowed_resources` MUST be a subset of
      `P.constraints.allowed_resources`.

  * For every constraint key `k` present in `P.constraints`, `k` MUST
    be present in `C.constraints` and satisfy its comparison rule
    above.

  * A child **MAY** add a **recognized** constraint key from the
    closed set above that was absent from `P.constraints` (further
    narrowing is permitted).

  * Any **unknown or unsupported** constraint key present in either
    `P.constraints` or `C.constraints` MUST fail closed: unknown keys
    in `C` not authorized by `P` return HTTP 403 (`scope_widened`);
    unsupported aggregate constraints (e.g., `max_subtree`) on a
    stateless/offline PEP return HTTP 503 (`unenforceable_constraint`,
    `NEG-13`).

* **Redelegation Flag:** If the parent grant sets `allow_redelegation`
  to `false` (or omits it), any derived child grant MUST be rejected
  with HTTP 403 Forbidden (`redelegation_disallowed`).

* **Depth Bounds:** Every token in the chain (including the leaf)
  MUST satisfy **`del_depth < del_max_depth`** (with
  `del_max_depth >= 1`). Each child MUST carry both `del_depth` and
  `del_max_depth`, and satisfy
  `child.del_depth == parent.del_depth + 1` and
  `child.del_max_depth <= parent.del_max_depth`. Any omission or
  violation MUST be rejected with HTTP 403 Forbidden
  (`depth_exceeded`).

* **Signer vs. Holder Separation:** The PEP MUST distinguish the
  grant signer/issuer from the proof-of-possession holder bound to
  the current request.

### Request Authorization Against the Leaf Grant

Chain validity proves only that `DT_{n-1}` is a properly attenuated
descendant of `DT_0`; it does **not** by itself authorize the
incoming request. In Validation Step 4, the PEP **MUST** authorize the
actual HTTP or MCP request against at least one
`authorization_details` entry `entry` in `DT_{n-1}` whose `type` the
PEP implements (baseline: `"agent_delegation"`). All present claims
within that matching `entry` MUST be satisfied simultaneously:

* **`entry.scopes` (Operation / Tool Match):** The PEP maps the
  incoming HTTP method + route template (or MCP tool name and action
  verb, e.g., `tools/call` on `params.name`) to one or more required
  scope strings. Every required scope for the operation **MUST**
  appear in `entry.scopes` (exact byte-for-byte match).

* **`entry.constraints.path_prefix` (Normalized Request Path Match):**
  Extract the target path from the HTTP request URI (or MCP
  resource/path argument, e.g., `params.path`). Apply **RFC 3986
  syntax-based normalization** ({{RFC3986}}, Section 6.2.2) -- reject
  empty segments (`//`), `.` / `..` segments, and encoded
  slashes/dots (`%2F`, `%2f`, `%2E`, `%2e`) rather than collapsing or
  decoding them. Using the same `norm(p)` helper defined above
  (stripping one trailing `/` except on `"/"`), the request path `R`
  is authorized **if and only if**
  `norm(entry.constraints.path_prefix) == "/"`,
  `norm(R) == norm(entry.constraints.path_prefix)`, or `norm(R)`
  begins with `norm(entry.constraints.path_prefix) + "/"`. For
  example, `entry.constraints.path_prefix = "/org/a"` authorizes
  `/org/a`, `/org/a/`, and `/org/a/b`, and **MUST reject** `/org/ab`,
  `/org/a%2Fb`, and `/org/a/../b`.

* **`entry.constraints.max_amount` (Numeric Value Bound):** When
  `entry.constraints.max_amount` is present, the request's mapped
  monetary or quantitative amount parameter (e.g., `params.amount`)
  **MUST** be a finite JSON number `>= 0` satisfying
  `request.amount <= entry.constraints.max_amount`. Missing,
  negative, non-numeric, or `> entry.constraints.max_amount` values
  fail closed.

* **`entry.constraints.allowed_resources` (Target Resource Identifier
  Match):** When `entry.constraints.allowed_resources` is present,
  the request's mapped discrete resource identifier (e.g., HTTP
  path/query resource ID or MCP `params.resource_id` / `params.uri`)
  **MUST** match an entry in `entry.constraints.allowed_resources`
  (exact byte-for-byte match).

If **no** supported `authorization_details` entry in `DT_{n-1}`
satisfies all four checks, or if a required request parameter is
missing or malformed under the constraint, the PEP **MUST** fail
closed with **HTTP 403 Forbidden** (`action_unauthorized`,
`urn:ietf:params:wimse:error:action-unauthorized`,
`outcome_class = policy`).

> **Open Question / Request for Reviewer Feedback (Scope and Field
> Mapping Manifest):** This profile leaves the exact mapping from
> HTTP routes and MCP tool invocations to `entry.scopes` and
> request-field locations to deployment configuration, matching
> {{I-D.asor-wimse-agent-delegation-chain}}'s expectation that
> companion profiles specify action semantics. Reviewers are invited
> to comment on whether `-02` should standardize:
>
> 1. **Default scope derivation:**
>    `http:<lowercase_method>:<route_template>` for HTTP requests and
>    `mcp:tool:<params.name>` for MCP `tools/call` invocations; and
>
> 2. **Optional declarative binding manifest:** static per-endpoint
>    JSON/YAML declarations mapping `operation` -> `required_scopes`
>    and `field_bindings` expressed as RFC 6901 JSON Pointers
>    {{RFC6901}} (e.g., `{"path_prefix": "/params/ledger_path",
>    "max_amount": "/amount", "allowed_resources": "/account_id"}`).

#### Field Bindings Extraction

When a declarative binding manifest is carried in `field_bindings` (RFC 6901
JSON Pointers {{RFC6901}}), extraction MUST apply the following rules.

**Closed argument surface.** Enumerate every present leaf path in the incoming
tool arguments. A leaf path is a pointer to a present value that is not a JSON
object; an empty object contributes no leaf path. Arrays are addressed by the
explicit `-04` choice in "Explicit `-04` decision point — array handling"
below: under the proposed array-as-leaf rule an array is a leaf value and is
not traversed for surface enumeration. Every scalar leaf — including `null`,
`0`, and `false` — is a present leaf and MUST be enumerated. A key whose value
is `null` is present and MUST be covered by the allowed set; an absent key
contributes no leaf path and is distinct from a present `null`. Every present
leaf pointer MUST appear in the manifest's allowed set; a present pointer absent
from the allowed set MUST fail closed with an unexpected-argument denial. Naming
a pointer in the manifest records that the gate considered it even when no
constraint further restricts the value.

A manifest pointer MUST be unique. A duplicate pointer MUST fail closed as an
invalid manifest.

**RFC 6901 decoding and pointer edges.** Decode manifest pointers with a single
pass: `~1` decodes to `/`, `~0` decodes to `~`, and `~01` decodes to the literal
key `~1` (not `/`). Any invalid escape (`~2` or a trailing `~`), or a non-empty
pointer without a leading `/`, MUST fail closed as an invalid manifest pointer.
An empty pointer (`""`) addresses the whole arguments document; `"/"` addresses
the member with the empty-string key `""`.

Array-index syntax depends on the explicit `-04` choice below. Under the
proposed array-as-leaf rule, no pointer resolves through an array, and a pointer
that would traverse an array MUST fail closed as an argument type mismatch.
Under the PR #30 traversal rule, array-index tokens are syntactically valid only
when they are `0` or match `[1-9][0-9]*`; `-`, leading zeros, and non-numeric
tokens are invalid pointer syntax. `-04` must select one rule (see Conformance
fixtures for the divergence from PR #30 on this point).

**Whitespace-only strings.** For presence checks, a value is missing when the
key is absent or its value is `null`, an empty string, or a whitespace-only
string. A whitespace-only string is a string all of whose characters have the
Unicode `White_Space` property. A whitespace-only value MUST be treated as a
missing required argument, not as a valid string and not as a type mismatch.
Zero and false remain valid values.

**Traversal restrictions.** Pointer resolution MUST use own properties only. An
extractor or manifest path that traverses a member named `__proto__`,
`constructor`, or `prototype` MUST fail closed as an invalid manifest. Under
Option A below, extraction that traverses through an array MUST fail closed
(argument type mismatch). No default value is substituted. Path matching is
exact and case-sensitive.

**Explicit `-04` decision point — array handling:** two candidate rules are
open, not silently mixed in this text. Option A (proposed here): an array is a
leaf for surface enumeration and pointer traversal through arrays is rejected as
an argument type mismatch. Option B (PR #30): pointers may traverse arrays
(`/items/0/amount` covers index 0 only). `-04` must select one rule explicitly;
the fixtures and this text should then be aligned to that choice.

**Ordering.** Extraction failures follow the host profile's first-failure-wins
check order. Within extraction the precedence is: invalid pointer / prototype
traversal → closed argument surface → missing / whitespace-only required
argument → range/constraint evaluation. A missing or whitespace-only required
argument therefore precedes range/constraint evaluation.

**Conformance fixtures.** This text adds no fixtures. PR #30's
`conformance/fixtures/field-bindings/` currently traverses arrays (e.g.,
`/items/0/amount` covers index 0 only), which diverges from the array-as-leaf
rule above; `-04` must choose one explicitly and fixtures will be reconciled
once a rule is selected.

## Proof-of-Possession Binding, Chain Authorization, and Trust Anchors

* **Parent-Holder-to-Child-Issuer Binding (Single Deterministic
  Rule):** For every derived hop `i > 0`, the PEP **MUST** verify
  both:

  1. `DT_i.iss` equals the issuer/key identifier explicitly bound to
     `DT_{i-1}`'s confirmation key (`cnf.jwk` / `cnf.jkt`) in the
     verifier's trust anchor or key registry, **and**

  2. `DT_i`'s JWS signature verifies under the key identified by
     `DT_{i-1}`'s holder confirmation key (`cnf.jwk`, or the key
     whose RFC 7638 JWK SHA-256 thumbprint matches `cnf.jkt`).
     `DT_{i-1}.sub` names the principal, not the issuing delegation
     agent, and is **not** a valid fallback for `DT_i.iss`. Mismatch
     on either check MUST fail closed with HTTP 401 Unauthorized
     (`invalid_issuer`) and return the uniform DPoP
     `WWW-Authenticate` challenge.

* **DPoP Proof Binding:** Where DPoP {{RFC9449}} or equivalent
  sender-constrained proof is required, the PEP MUST verify the proof
  signature, freshness, HTTP method (`htm`) and URI (`htu`) binding,
  access/grant token hash (`ath`) binding, and confirmation key
  thumbprint (`cnf.jkt`, computed per {{RFC7638}} from `cnf.jwk` when
  present). As a profile constraint for trust anchor and policy
  mapping, implementations MUST enforce key separation and per-issuer
  key registration so the root token `DT_0`'s signing key is
  explicitly bound to its registered trust anchor.

* **Protected Resource Metadata and Uniform `401` Challenge:** For
  MCP Streamable HTTP transports conforming to MCP Revision 2026-07-28
  {{MCP}}, protected endpoints MUST advertise RFC 9728 Protected
  Resource Metadata {{RFC9728}}, including
  `dpop_signing_alg_values_supported` (including `ES256`) and
  `dpop_bound_access_tokens_required`. All HTTP 401 Unauthorized
  responses (missing/invalid DPoP proof, `ath` mismatch, `cnf.jkt`
  mismatch, untrusted issuer signature, not-yet-valid token, expired
  grant, or revoked token) MUST return the uniform challenge header
  `WWW-Authenticate: DPoP resource_metadata="...", algs="...",
  error="invalid_token"`.

## Single-Use Grant Lifecycle and Dual-Record State Machine

To eliminate single-use bypasses across differing `action_id` values
or payload substitutions, the PEP or target resource server MUST
maintain **three logically distinct, atomically updated structures**
in linearizable shared storage across all PEP replicas serving the
protected receiver:

1. **Grant-Redemption Record (keyed strictly by `jti`):** Permanently
   records first use of a single-use `jti` bound to
   `(sub, action_id, op_fingerprint, request_id, cnf.jkt)`.

2. **Action-Idempotency Record (keyed strictly by `(sub,
   action_id)`):** Tracks execution of the logical side effect across
   retries and grants.

   * **Retention and Purge Deadline:** `COMMITTED` and `ABORTED`
     Action-Idempotency Records MUST be retained until
     `current_time > max(associated jti exp) + clock_skew_secs +
     reconciliation_window` (or permanently if the receiver requires
     unbounded single-use idempotency). After that deadline, a
     deployment MAY purge the Action-Idempotency Record; `action_id`
     uniqueness is bounded to that retention period, while any
     Grant-Redemption Record (`jti`) remains permanently stored.

3. **Request-Idempotency Index (atomic unique key `(sub,
   request_id)`):** Maintained in the same linearizable shared store
   and written atomically alongside the Grant-Redemption and
   Action-Idempotency records during the initial `CAS` transition.
   Maps `(sub, request_id)` to `(jti, action_id, op_fingerprint)`.

   * **Retention and Purge Deadline:** Entries MUST be retained until
     at least `current_time > max(associated jti exp) +
     clock_skew_secs + reconciliation_window` (matching the
     Action-Idempotency Record retention floor). Deployments
     requiring unbounded idempotency-key uniqueness MUST retain these
     entries permanently; purging before that deadline is prohibited.

   * **Operation Fingerprint (`op_fingerprint`):** Lowercase hex
     SHA-256 digest over the UTF-8 canonical string
     `METHOD + "\n" + ORIGIN + "\n" + NORMALIZED_PATH + "\n" +
     CANONICAL_QUERY + "\n" + CANONICAL_JSON_BODY`, where:

     * `METHOD` is the uppercase ASCII HTTP method (e.g., `POST`).

     * `ORIGIN` is `scheme://host[:non-default-port]` using lowercase
       scheme and host, omitting `:80` for `http` and `:443` for
       `https`. Behind a reverse proxy, the PEP MUST use the
       **externally addressed origin** (matching the configured
       public origin / DPoP `htu`), never an internal backend
       container hostname.

     * `NORMALIZED_PATH` applies **RFC 3986 syntax-based
       normalization** ({{RFC3986}}, Section 6.2.2): dot-segments
       removed, unreserved percent-encoded bytes decoded, and
       remaining percent-encoding hex digits uppercased.

     * `CANONICAL_QUERY` splits the raw query string on `&`, splits
       each component on the first `=`, treats empty values (`k=`)
       and bare keys (`k`) as `""`, decodes `+` as space (`0x20`),
       decodes unreserved percent-encoded bytes, UTF-8
       percent-encodes any raw non-ASCII bytes and reserved bytes
       using uppercase hex (e.g., `%C3%A9`), rejects invalid `%`
       escape sequences with HTTP 400 Bad Request
       (`invalid_delegation_chain`), preserves repeated keys, and
       sorts all `(key, value)` pairs lexicographically by UTF-8 byte
       order (key first, then value) before joining with `=` and `&`
       (empty string if no query parameters).

     * `CANONICAL_JSON_BODY` is serialized using **JSON
       Canonicalization Scheme (JCS)** ({{RFC8785}}). When the HTTP
       request body is absent (zero bytes), `CANONICAL_JSON_BODY` is
       the empty byte sequence `""` (not `{}` or `null`).

   * **Fingerprint Test Vectors (Informative):**

     * *Vector 1 (POST with reordered query params, repeated keys,
       +/percent-encoding, JCS body):*
       * Raw: `POST https://mcp.example.org/mcp/tools/write?`
         `tag=caf%C3%A9&note=hello+world&b=2&b=1` with body
         `{"params":{"path":"/org/alpha","amount":50},`
         `"action_id":"act-001"}`
       * Canonical string:
         `POST\nhttps://mcp.example.org\n/mcp/tools/write\n`
         `b=1&b=2&note=hello%20world&tag=caf%C3%A9\n`
         `{"action_id":"act-001","params":{"amount":50,`
         `"path":"/org/alpha"}}`
       * Expected digest:
         `sha256_hex:5c3956c505d72180600072514507575762ad99e7`
         `ef7a0f794213f8210cd00d2c`

     * *Vector 2 (GET with absent body and empty query):*
       * Raw: `GET https://mcp.example.org/mcp/tools/status` with
         absent (0-byte) body
       * Canonical string:
         `GET\nhttps://mcp.example.org\n/mcp/tools/status\n\n`
       * Expected digest:
         `sha256_hex:6500765c69ea66ab4850ce62f478ddb27004e431`
         `5708309596904291aa388b74`

     * *Vector 3 (POST with empty JSON object body):*
       * Raw: `POST https://mcp.example.org/mcp/tools/ping` with body
         `{}`
       * Canonical string:
         `POST\nhttps://mcp.example.org\n/mcp/tools/ping\n\n{}`
       * Expected digest:
         `sha256_hex:b2e6b1e3cbd22db6a565e7bb9fa56049011446ed`
         `fa073812798c4f817a2def4b`

   * **Request Identifier (`request_id`):** Carried in
     `Idempotency-Key` (ASCII token/UUID, `1-128` characters) and
     enforced uniquely under the key **`(sub, request_id)`**.

### Deterministic State-Machine Check Order (Step 6)

To resolve overlapping conditions unambiguously, the PEP MUST
evaluate Step 6 checks in this exact order:

1. **Lifecycle Holder and Principal Binding (`sub`, `cnf.jkt`):** A
   DPoP proof signature or `cnf.jkt` mismatch against the presented
   token fails earlier in **Step 2 with HTTP 401 Unauthorized**
   (`invalid_dpop`). In Step 6, if a valid proof's `sub` or `cnf.jkt`
   differs from the stored `jti` or `(sub, action_id)` record, fail
   closed with **HTTP 403 Forbidden** (`grant_replayed`).

2. **Grant-Redemption Check (`jti`):** If `jti` already exists in the
   Grant-Redemption Record and **any** of
   `(action_id, op_fingerprint, request_id)` differs from the stored
   binding, fail closed with **HTTP 403 Forbidden**
   (`grant_replayed`). An `ABORTED` `jti` MUST NEVER be reused.

3. **Request Identifier Check (`(sub, request_id)`):** If
   `(sub, request_id)` already exists in the Request-Idempotency
   Index with a different `action_id` or `op_fingerprint`, fail
   closed with **HTTP 409 Conflict** (`idempotency_key_reused`).

4. **Action Fingerprint Check (`(sub, action_id)`):** For a *fresh*
   `jti`, if `(sub, action_id)` already exists in any state
   (`IN_FLIGHT`, `COMMITTED`, or `ABORTED`) with a different
   `op_fingerprint`, fail closed with **HTTP 409 Conflict**
   (`action_conflict`).

5. **State-Specific Transition (`IN_FLIGHT`, `COMMITTED`,
   `ABORTED`):** Apply the row matching the current persisted state
   in the table below.

### Persisted States (Three-State Machine)

Each Action-Idempotency Record persists in exactly one of three
atomic states. (`AMBIGUOUS` is **not** a persisted state; it is an
observable reconciliation condition returned when provider status is
unavailable while a record remains in `IN_FLIGHT`.) **Lease expiry
alone never proves execution or non-execution**; it only authorizes
the gate to initiate provider reconciliation.

| State | Trigger (Checks 1-4 pass) | Next | Result / Error |
| :--- | :--- | :--- | :--- |
| *(none)* | First valid fresh `jti` | `IN_FLIGHT` | Dispatch once (CAS) |
| `IN_FLIGHT` | Known active, exact retry | `IN_FLIGHT` | 409 `operation_in_flight` |
| `IN_FLIGHT` | Known active, fresh grant | `IN_FLIGHT` | 409 `action_in_flight` |
| `IN_FLIGHT` | Provider confirms exec | `COMMITTED` | Save receipt digest |
| `IN_FLIGHT` | Provider confirms none | `ABORTED` | 403 `reauth_required` |
| `IN_FLIGHT` | Reconcile unavailable | `IN_FLIGHT` | 503 + `Retry-After` |
| `COMMITTED` | Auth recovery (orig `jti`) | `COMMITTED` | 200 cached receipt |
| `COMMITTED` | New `jti` or bad recovery | `COMMITTED` | 403 `grant_replayed` |
| `ABORTED` | Replay same `jti` | `ABORTED` | 403 `reauth_required` |
| `ABORTED` | Fresh `jti` + `request_id` | `IN_FLIGHT` | Dispatch once |

For an action known to be in flight, apply the two retry rows
only after Checks 1-4 in Section 3.4.1 pass. Compare the
submission with the active reservation for `(sub, action_id)`
under the same holder (`cnf.jkt`) and `op_fingerprint`:

* An exact retry presents the original grant `jti` and the
  original `request_id`. Return HTTP 409 (`operation_in_flight`).
* A fresh grant `jti` selects HTTP 409 (`action_in_flight`)
  even when the `request_id` is unchanged. An unused request
  key with a fresh grant gives the same result.

In either case the PEP MUST preserve the original reservation
and MUST NOT dispatch the action again. A retry with the
original grant and a changed `request_id` fails the earlier
grant-redemption check. The identifier compared here is
the grant's `jti`. Apply Section 3.3 to each submission's proof.

**Unambiguous Retry Boundary (`409` vs. `503`):** Implementations MUST
return **HTTP 409 Conflict** when the gate **knows** the action is
still `IN_FLIGHT`, and **HTTP 503 Service Unavailable with
`Retry-After`** when the gate or downstream provider status is
**unavailable** and the outcome cannot be established (`AMBIGUOUS`).

## Freshness and Revocation Propagation

A PEP MUST reject expired grants
(`current_time >= exp + clock_skew_secs`) with HTTP 401 Unauthorized
(`token_expired`).

When a current, authoritative status assertion establishes revocation
of ANY token in the presented chain (root, intermediate, or leaf,
including after a successful refresh of an expired cache entry), the
PEP MUST deny the request with HTTP 401 Unauthorized, include the
uniform challenge `WWW-Authenticate: DPoP resource_metadata="...",
algs="...", error="invalid_token"` {{RFC9449}} {{RFC9728}}, record
`outcome_class = policy` and `reason_code = revoked`, and MUST NOT
disclose which hop in the chain was revoked.

For each status list in Section 2.3, `now` is the decision time
(`current_time`). The PEP MUST apply all of the following checks:

* **Issuance.** Exclude a list with a missing `iat` or an `iat`
  later than `now` plus the configured status clock tolerance
  from both ordering and use. A list within that tolerance can
  supersede an older list under Section 2.3 even before it is
  usable. Clock tolerance MUST NOT extend a list's deadlines.

* **Expiry and age.** The list MUST have a signed `exp` or the
  PEP MUST have a configured `max_status_age`, or both. For use,
  require `now < exp` when `exp` is present. When an age limit
  is configured, require `0 <= now - iat < max_status_age` using
  the list's signed `iat`. Do not clamp a negative age to zero.
  Both tests apply when both limits exist. With only `exp`,
  an `iat` within the future-clock tolerance passes the issuance
  check even if it is later than `now`.

* **Cache reuse.** An answer is cached for every check except
  the one for which it was retrieved. `resolved_at` is the time
  the PEP or its trusted resolver successfully retrieved this
  copy. A resolver cache hit preserves that time. A copy fetched
  before this check, including by background refresh, counts as
  cached even on first delivery to the PEP. For reuse, require
  `now < resolved_at + ttl`. If `ttl` is absent, use a configured
  finite reuse interval. Without either bound the PEP MUST NOT
  reuse that copy. Only successful retrieval advances
  `resolved_at`. A cache read, transfer, restart or failed refresh
  does not. Retrieving the same token cannot extend its signed
  expiry or age limit.

For TSL, the PEP MUST give the signed `exp` and `ttl` claims
priority over HTTP cache headers (Section 8.2 of {{RFC10100}}).
HTTP freshness cannot extend these limits or supply the
configured reuse interval when `ttl` is absent. A present
`ttl` in a JWT MUST be a positive JSON number even on first
retrieval. An invalid value is not an absent claim. The strict
reuse cutoff at equality is a rule of this profile in addition
to the refresh guidance in Sections 8.3 and 13.7 of {{RFC10100}}.

An unusable list alone does not determine the response. Apply
Section 2.3 for ordering, retrieval and the final status decision.
For example, absent a higher-priority condition, a stale list
with no usable replacement yields `revocation_stale` if the
resolver was reached, and `revocation_unreachable` if a required
lookup timed out. A malformed list alone with no usable
replacement yields `status_unknown`.

## Deterministic Error Mapping and Precedence

On any request with multiple faults, the **first failing check** in
the validation order determines the response. Each error code maps to
one HTTP status, Problem Details `type` ({{RFC9457}}) formed as
`urn:ietf:params:wimse:error:<hyphenated-reason-code>`, `outcome_class`,
and retry policy. All `401` responses MUST include the uniform
`WWW-Authenticate: DPoP resource_metadata="...", algs="...",
error="invalid_token"` challenge header; other statuses omit it.

| Reason Code | HTTP | Class | Retry |
| :--- | :--- | :--- | :--- |
| `invalid_delegation_chain` | 400 | `policy` | No |
| `missing_idempotency_key` | 400 | `policy` | No |
| `missing_action_id` | 400 | `policy` | No |
| `unsupported_authorization_detail` | 400 | `policy` | No |
| `unsupported_constraint` | 400 | `policy` | No |
| `invalid_dpop` | 401 | `policy` | Re-auth |
| `invalid_ath` | 401 | `policy` | Re-auth |
| `invalid_issuer` | 401 | `policy` | Re-auth |
| `token_not_yet_valid` | 401 | `policy` | Wait |
| `token_expired` | 401 | `policy` | Re-auth |
| `revoked` | 401 | `policy` | No |
| `scope_widened` | 403 | `policy` | No |
| `action_unauthorized` | 403 | `policy` | No |
| `unsafe_constraint_translation` | 403 | `policy` | No |
| `validity_widened` | 403 | `policy` | No |
| `depth_exceeded` | 403 | `policy` | No |
| `redelegation_disallowed` | 403 | `policy` | No |
| `invalid_audience` | 403 | `policy` | No |
| `invalid_parent_hash` | 403 | `policy` | No |
| `grant_replayed` | 403 | `policy` | No |
| `reauth_required` | 403 | `policy` | New grant |
| `action_conflict` | 409 | `policy` | No |
| `idempotency_key_reused` | 409 | `policy` | No |
| `operation_in_flight` | 409 | `availability` | Poll |
| `action_in_flight` | 409 | `availability` | Poll |
| `header_too_large` | 431 | `policy` | No |
| `reconciliation_unavailable` | 503 | `availability` | Yes |
| `revocation_unreachable` | 503 | `availability` | Yes |
| `revocation_stale` | 503 | `availability` | Yes |
| `status_unknown` | 503 | `availability` | Yes |
| `unenforceable_constraint` | 503 | `could_not_verify` | Yes |

# Execution Provenance and Audit Correlation

Every PEP decision (allow, deny, hold, or fail-closed) and subsequent
execution outcome SHOULD emit a structured audit record containing the
chain `jti` values, `par_hash` links, holder `cnf.jkt`, PEP decision
reason, and an outcome correlation identifier so downstream auditors
can reconstruct exact authority and side-effect history. Keeping
correlation identifiers outside the core delegation token draft and
binding each token's `jti` and `par_hash` to the gate decision in
this profile aligns with the record layout in Section 4.7 of
{{I-D.gilda-audit-agent-audit-record}}. Gate Decision Records MUST
distinguish `outcome_class = could_not_verify`
(`reason_code = unenforceable_constraint`) from policy denials
(`outcome_class = policy`) and infrastructure outages
(`outcome_class = availability`).

**Receipt Schema Alignment (`nti-spec` / `INCONCLUSIVE`):** When
emitting or validating conformance receipts using the `nti-spec` JSON
schema in `conformance/schema/`, implementations SHOULD align
gate-decision and receiver-observation ambiguity states with the
schema's fail-closed `INCONCLUSIVE` verdict:
`outcome_class = could_not_verify`, unresolved `availability` errors
(`revocation_stale`, `revocation_unreachable`, `status_unknown`), and
`receiver_observation` `outcome = unverified` MUST NOT be promoted to
pass/allow verdicts.

# Conformance Matrix

## Positive Conformance Cases

Implementations SHOULD pass valid baseline flows:

* **POS-01**: Valid single-hop or multi-hop attenuated grant chain
  with matching `aud`, valid `par_hash` chain,
  parent-holder-to-child-issuer key and `iss` binding, valid token
  self-validity and parent-child `iat`/`nbf`/`exp` bounds,
  `del_depth < del_max_depth`, leaf byte-for-byte equal to
  `Authorization: DPoP`, and valid DPoP proof succeeds and emits
  correlated audit event.

* **POS-02**: Single-use grant with a fresh `jti` and
  `(sub, action_id, op_fingerprint)` transitions
  `IN_FLIGHT -> COMMITTED` once and executes the target operation
  once.

* **POS-03**: Post-dispatch lost-response recovery resolves via
  provider reconciliation, settling the action to `COMMITTED` with
  zero duplicate side effects and returning the cached execution
  receipt when `sub`, `cnf.jkt`, **original `jti`**, `action_id`,
  `request_id`, and `op_fingerprint` all match.

* **POS-04**: An otherwise usable cached list was issued 299
  seconds ago and retrieved 279 seconds ago. With `max_status_age`
  set to 300 seconds and both the signed expiry and cache reuse
  deadline still in the future, the list passes the time checks.
  At a signed age of 300 seconds it fails even if the cache is
  only 280 seconds old.

* **POS-05**: Token with `iat == current_time + clock_skew_secs` (and
  `nbf == current_time + clock_skew_secs` when present) is accepted
  as within the tolerated clock-skew boundary.

* **POS-06**: Valid chain where the incoming HTTP/MCP request matches
  the leaf token's `entry.scopes`, normalized
  `entry.constraints.path_prefix` (segment boundary, e.g., `/org/a`
  authorizing `/org/a/docs`), `amount <= entry.constraints.max_amount`,
  and `resource_id` in `entry.constraints.allowed_resources` succeeds
  through Step 4.

## Negative and Edge-Case Conformance Matrix

Conformant PEPs MUST handle the following cases deterministically.

### Generic `receiver_observation` Evidence Rule

The **conformance test harness** (not the PEP) owns
`receiver_observation` evidence collection and grading. For
zero-arrival assertions on denied requests, the harness MUST identify
`protected_receiver_id`, bind every delivery attempt across
`required_paths` vs. `observed_paths` (`coverage_complete`), record
`denied_at_unix`, `reason_code`, `observation_deadline_unix`, and
`arrival_log_digest`, and report one of three verdicts:

* `refuted`: One or more attributable arrivals observed on any
  in-scope path.

* `supported`: Zero attributable arrivals across all in-scope paths
  through `observation_deadline_unix` with `coverage_complete: true`.

* `unverified`: Zero observed arrivals on covered paths, but coverage
  is incomplete. Partial coverage MUST NOT be upgraded to
  `supported`.

(For an informative non-WIMSE gap mapping example, see
{{app-asin-hhc}}.)

| ID | Condition | Outcome | Reason | Code |
| :--- | :--- | :--- | :--- | :--- |
| `NEG-01` | Scope widen or dupe | DENY | `scope_widened` | 403 |
| `NEG-02` | Broken `par_hash` | DENY | `invalid_parent_hash` | 403 |
| `NEG-03` | Depth limit / missing | DENY | `depth_exceeded` | 403 |
| `NEG-04` | No redelegation | DENY | `redelegation_disallowed` | 403 |
| `NEG-05` | `aud` mismatch | DENY | `invalid_audience` | 403 |
| `NEG-06` | Bad DPoP / `cnf.jkt` | DENY | `invalid_dpop` | 401 |
| `NEG-07` | `ath` mismatch | DENY | `invalid_ath` | 401 |
| `NEG-08` | Bad `iss` / key bind | DENY | `invalid_issuer` | 401 |
| `NEG-09a` | Expired grant (`exp`) | DENY | `token_expired` | 401 |
| `NEG-09b` | Future `iat` | DENY | `token_not_yet_valid` | 401 |
| `NEG-09c` | Future `nbf` | DENY | `token_not_yet_valid` | 401 |
| `NEG-09d` | Child pre-dates parent | DENY | `validity_widened` | 403 |
| `NEG-10a` | Replay `COMMITTED` `jti` | DENY | `grant_replayed` | 403 |
| `NEG-10b` | Active, exact retry | HOLD | `operation_in_flight` | 409 |
| `NEG-10c` | Unknown pre-dispatch | FAIL | `reconciliation_unavailable` | 503 |
| `NEG-10d` | Same action, fresh grant, unused key, changed fingerprint | DENY | `action_conflict` | 409 |
| `NEG-10e` | Confirmed `ABORTED` | DENY | `reauth_required` | 403 |
| `NEG-10f` | Active, fresh grant, same key | HOLD | `action_in_flight` | 409 |
| `NEG-11` | Revoked token in chain | DENY | `revoked` | 401 |
| `NEG-12a` | Stale, lookup completed, no replacement | FAIL | `revocation_stale` | 503 |
| `NEG-12b` | Stale + unreachable | FAIL | `revocation_unreachable` | 503 |
| `NEG-13` | Unenforceable rule | FAIL | `unenforceable_constraint` | 503 |
| `NEG-14` | Non-WIMSE ({{app-asin-hhc}}) | INFO | `n/a` | n/a |
| `NEG-15` | Empty chain `[]` | DENY | `invalid_delegation_chain` | 400 |
| `NEG-16` | Duplicate header | DENY | `invalid_delegation_chain` | 400 |
| `NEG-17` | Bad encoding / dup key | DENY | `invalid_delegation_chain` | 400 |
| `NEG-18` | Header > 16,384 bytes | DENY | `header_too_large` | 431 |
| `NEG-19` | Bad `-04` detail | DENY | `unsupported_authorization_detail` | 400 |
| `NEG-20` | Unsafe path xlate | DENY | `unsafe_constraint_translation` | 403 |
| `NEG-21` | Unknown detail `type` | DENY | `unsupported_authorization_detail` | 400 |
| `NEG-22a` | Missing leaf scope | DENY | `action_unauthorized` | 403 |
| `NEG-22b` | Path outside prefix | DENY | `action_unauthorized` | 403 |
| `NEG-22c` | Amount > `max_amount` | DENY | `action_unauthorized` | 403 |
| `NEG-22d` | Resource not allowed | DENY | `action_unauthorized` | 403 |

# Security Considerations

Separating confirmed replay (`grant_replayed`) from known in-flight
retries (`operation_in_flight` / `action_in_flight`, HTTP 409) and
unavailable reconciliation (`reconciliation_unavailable`, HTTP 503)
prevents both duplicate side effects and misleading failure signals.
Atomic uniqueness across `jti`, `(sub, action_id)` with
`op_fingerprint`, and the `(sub, request_id)` Request-Idempotency
Index backed by linearizable shared storage prevents single-use
bypasses across PEP replicas or modified payloads. State transitions
MUST be bound to authenticated grant/holder context so
unauthenticated probing cannot enumerate grant execution states.

# IANA Considerations

Upon Working Group adoption and publication, the WIMSE Working Group
requests the following **pending** IANA registrations via this
document (none are currently assigned; pending assignment,
implementations MUST use the `urn:ietf:params:wimse:error:*`
identifiers defined in this document rather than ad-hoc aliases):

1. **HTTP Field Name Registry ({{RFC9110}}, Section 16.3):**

   * Field Name: `WIMSE-Delegation-Chain`

   * Status: Pending Permanent Registration

   * Change Controller: IETF (WIMSE Working Group)

   * Reference: This document

2. **IETF URN `params` Sub-namespace Registry ({{RFC3553}}, Section
   4, IETF Review):**

   * **Registry Name:** `wimse` (under `urn:ietf:params:`) -- defines
     the `urn:ietf:params:wimse:error` sub-namespace for profile
     error identifiers
     (`urn:ietf:params:wimse:error:<hyphenated-reason-code>`).

* Refined single-use grant error handling by separating confirmed replay (NEG-10a, HTTP 403, `urn:ietf:params:wimse:error:grant-replayed`) from request-level post-dispatch in-flight retry (NEG-10b, HTTP 409/503, `urn:ietf:params:wimse:error:operation-in-flight` / `urn:ietf:params:wimse:error:action-in-flight`) and pre-dispatch worker halt / non-execution verification (NEG-10c, HTTP 409/503/403), incorporating use cases contributed via EMILIA Protocol.
* Expanded Section 3.4 to decouple grant redemption from side-effect action tracking, defining provider reconciliation rules for confirmed execution, authoritative non-execution with re-authorization requirements, and unresolved provider states.
* Updated Problem Statement, Audit Correlation, and Security Considerations to reflect ambiguous-outcome state tracking.
* Incorporated unenforceable aggregate constraint handling (NEG-13, HTTP 503, `outcome_class = could_not_verify` / `reason_code = unenforceable_constraint`) for stateless or offline PEPs, alongside coordinated allocation references to `draft-asor-wimse-agent-delegation-chain` Section 9.4.
* Specified the profile freshness rules in Section 3.5: anchored `max_status_age` to the status list's `iat`, changed freshness eligibility to the half-open interval `[0, max_status_age)` (treating `age == max_status_age` as unusable), applied all configured and signed deadlines, specified cache continuity across restart and transfer, and distinguished `status_unknown` (conflicts/unmapped values) from `revocation_unreachable` and explicit `revoked` reason codes in the conformance matrix.
* Added trust anchor key separation and per-issuer key registration constraints in Section 3.3, aligned `authorization_details` to `(type, scopes, constraints)`, noted the stricter depth rule relative to step 3, clarified step 7 / step 8 references in Section 1.1, and linked audit correlation (`jti`, `par_hash`) to `draft-gilda-audit-agent-audit-record` Section 4.7.
* Added trust-plane / enforcement-plane cross-reference note in Section 2.1 pointing to Sections 10.1.1, 10.5, 10.7, 10.9, and 10.10 of `draft-tanase-ain-authoritative-resolution-01`.
* Added `SHOULD` 8-16 KB header sizing budget and HTTP 431 fail-closed handling for `WIMSE-Delegation-Chain` in Section 3.3.
* Required signed-answer binding control and `DT_0` `client_id` seed alignment in `POS-03` (Section 5.1).
* Aligned Section 4 with the `nti-spec` receipt JSON schema and fail-closed `INCONCLUSIVE` verdict mapping from `conformance/schema/`.
* Added support for chain-scoped `DT_0.sub` principal references resolvable only by the root issuer ([I-D.molas-agent-principal-refs]) with byte-for-byte equality constraints across hops, and updated MCP Streamable HTTP transport bindings to MCP Revision 2026-07-28 with RFC 9728 Protected Resource Metadata discovery and DPoP challenge parameters.
* Incorporated the recomputable `receiver_observation` evidence bundle (`protected_receiver_id`, `in_scope_paths` with `coverage_complete`, `denied_at_unix`, `denial_reason_code`, `observation_deadline_unix` with clock source, `arrival_log_digest` with algorithm and canonicalization, and the three-state outcome enum `refuted` / `supported` / `unverified`) into Section 5.2.1, preserving the rule that partial coverage cannot be reported as `supported`.
* Updated Section 5.2 conformance rows for `NEG-08a` (initial `revocation_unreachable` reason when `endpoint_reachable` is false on a 400s cache refresh) and `NEG-10c` (including `503` alongside `409` while unresolved, keeping `403` for confirmed pre-dispatch non-execution), and clarified receiver-observation attribution edge cases (`C1` vs `C2` and unattributed first records).
* Refreshed Informative References with current WIMSE working group and related individual draft revisions.
* Spelled out `Ezell Applied Intelligence` in full in the document header.

   * **Specification:** This document.

   * **Repository:** https://www.iana.org/assignments/params/

   * **Index Value:** A lowercase ASCII string formed from the
     `reason_code` by replacing every underscore (`_`) with a hyphen
     (`-`), preserving all lowercase letters and digits verbatim, and
     omitting any leading or trailing punctuation (e.g.,
     `scope_widened` becomes
     `urn:ietf:params:wimse:error:scope-widened`,
     `invalid_delegation_chain` becomes
     `urn:ietf:params:wimse:error:invalid-delegation-chain`). No
     numeric index value is assigned.

3. **JSON Web Token (JWT) Claims Registry:**

   * Claim Name: `allow_redelegation`

   * Claim Description: Boolean indicating whether the holder may
     derive a child delegation token (default `false` if omitted).

   * Change Controller: IETF (WIMSE Working Group)

   * Reference: This document

Claims `del_depth`, `del_max_depth`, and `par_hash` are **not**
requested for registration by this profile to avoid duplicate
registry entries. Single-entry ownership for those claims is being
coordinated upstream between
{{I-D.asor-wimse-agent-delegation-chain}} (`-04`) and
{{I-D.niyikiza-oauth-attenuating-agent-tokens}} (`-02`).

--- back

# Changes from -00 to -01 {#app-changes}

* Narrowed scope to HTTP and MCP Streamable HTTP transports.

* Defined `WIMSE-Delegation-Chain` wire format: strict UTF-8 JSON
  array encoded as unpadded `base64url`, inner JWS strict UTF-8 RFC
  8259 duplicate-key rejection (noting the distinction from `asor-04`
  JCS canonicalization), byte-for-byte leaf equality with
  `Authorization: DPoP`, relay forwarding vs. redelegating issuer
  append rule, empty/duplicate/malformed header rejection (400),
  fixed 16 KB limit (431), `Idempotency-Key` / `action_id` syntactic
  and missing-field rules, and first-failure-wins validation order
  (with Step 4 leaf-authority request authorization).

* Unified claim mapping with
  {{I-D.asor-wimse-agent-delegation-chain}}: `sub` equality
  (`grant_replayed` on mismatch), `client_id`, `cnf.jwk` / `cnf.jkt`
  thumbprint derivation ({{RFC7638}} / {{RFC7800}}), `par_hash`,
  pinned profile-local `del_max_depth` semantics (maximum chain
  length, required on every child, explicit upstream alignment note),
  aligned the authority mapping table with `-04`'s `prefix`, `max`,
  and `one_of` constraint vocabulary, and added explicit fail-closed
  compatibility rules (`unsupported_authorization_detail`,
  `unsupported_constraint`, and `unsafe_constraint_translation` for
  `path_prefix`).

* Tightened `path_prefix` rules with explicit `norm(p)`
  trailing-slash stripping and segment-boundary subset comparison
  (`/org/a` permits `/org/a`, `/org/a/`, `/org/a/b`; rejects
  `/org/ab`), and added normative leaf-token request authorization
  (`entry.scopes`, `entry.constraints.path_prefix`,
  `entry.constraints.max_amount`,
  `entry.constraints.allowed_resources`) with `action_unauthorized`
  (403) and an open question inviting reviewer feedback on default
  scope derivation and RFC 6901 JSON Pointer {{RFC6901}}
  field-binding manifests.

* Tightened child issuer rule to a single deterministic binding
  against the parent confirmation key (`cnf.jwk` / `cnf.jkt`),
  removing the `DT_{i-1}.sub` fallback.

* Aligned token self-validity and clock-skew prose with the strict
  `<= current_time + clock_skew_secs` inequalities, added boundary
  test `POS-05` and tightened `NEG-09a` / `NEG-09b`.

* Added atomic `(sub, request_id)` Request-Idempotency Index with
  retention/purge deadline and deterministic Step 6 lifecycle check
  order resolving overlaps between `sub`/`cnf.jkt` Step 2 vs. Step 6
  failures, `jti` reuse with changed `request_id`, and fresh `jti`
  with changed `op_fingerprint` on `COMMITTED` actions; added
  explicit purge-deadline formula, fingerprint edge cases (absent
  body, invalid `%` escapes, non-ASCII query bytes, proxy origin),
  and three validated SHA-256 test vectors.

* Moved the ASIN-HHC non-WIMSE worked example (`NEG-14`) and its 3
  documented residual schema errors out of the normative matrix into
  informative {{app-asin-hhc}}.

* **Informative Alignment Note:** This `-01` revision tracks the
  published {{I-D.asor-wimse-agent-delegation-chain}} baseline; any
  future step-8 accounting outcome codes will be reconciled in a
  subsequent revision once an updated upstream draft is posted to
  Datatracker.

* Added native `authorization_details.type` fail-closed handling with
  conformance case `NEG-21`, added `POS-06` and `NEG-22a`-`NEG-22d`
  for leaf-authority request authorization, split `NEG-10c`/`NEG-10e`
  and fixed `NEG-12b` to return single HTTP statuses, normalized
  conformance matrix numbering (`NEG-09a`-`NEG-09d`,
  `NEG-10a`-`NEG-10e`, `NEG-12a`-`NEG-12b`, and informative `NEG-14`
  cross-reference), synced `NEG-08` to `invalid_issuer`, completed
  the RFC 3553 Section 4 URN registration template, converted the
  document to strict `kramdown-rfc` YAML frontmatter for `xml2rfc` /
  Author Tools import, and narrowed tables and wrapped lines for
  `idnits`.

# Implementation Status {#app-impl}

* **Citadel Protocol Reference Verifier**: Reference implementation
  demonstrating PEP delegation chain validation, monotonic
  attenuation checking, and DPoP cryptographic binding verification.
  Its conformance branch runs automated CI verification against the
  profile's positive and negative test vectors.

* **EMILIA Protocol Reference Engine** {{EMILIA}}: Reference
  implementation implementing two-tier operation/action idempotency
  tracking, post-dispatch lost-response recovery, and authoritative
  pre-call non-execution provider reconciliation.

# Non-WIMSE Receiver Observation Worked Example (ASIN-HHC, NEG-14) {#app-asin-hhc}

ASIN-HHC is not a WIMSE implementation and claims no WIMSE
conformance or interoperability. This informative appendix documents
the `NEG-14` gap mapping worked example (QUEST-004 claim #2
settlement, ASIN-HHC ledger seq 807) against
`conformance/schema/fixture.schema.json`.

* **`receiver_observation` validation (0 errors):** Using
  `protected_receiver_id`, `coverage_complete: false`,
  `non_wimse_source: true`, `arrivals_observed_count: 1`, and
  `unsuppliable_fields: [denied_at_unix, reason_code,
  observation_deadline_unix, arrival_log_digest]`, the sub-schema
  validates cleanly and grades honestly as **`unverified`** (not
  `refuted`, and not `supported` due to incomplete path coverage:
  `observed_paths [direct]` vs. `required_paths [direct, retry]`).

* **`arrival_log_digest` vantage note:** Retains the sender-side
  ledger digest labeled wrong-vantage and counted in
  `unsuppliable_fields` because a receiver-vantage arrival log digest
  does not exist in the source record.

* **Three intentional residual full-fixture schema errors (outside
  `receiver_observation`):**

  1. `grant_chain` (`minItems: 1`): No WIMSE grant chain exists in
     the source system.

  2. `trust_anchors.max_status_age_secs` (`null`): No revocation
     status artifacts exist in the source system.

  3. `trust_anchors.clock_skew_secs` (`null`): No token validity
     windows exist in the source system.

# Acknowledgements {: numbered="no"}

The author wishes to thank Iman Schrock, Songbo Bu, J S He, Jiahui
Miao, Marc Miro i Rierola, Rafael Asor, Abisheak P, Yunpeng,
Ravindra Annam, Elena Tanase, Pavan Kumar Dubasi, Dick Brooks, and
Dennis Christie (ASIN-HHC), JABB Consulting Oy Ab (Polkulab), and
Ella (AI assistant, JABB Consulting) for their reviews, worked examples,
Nordic corporate signing-authority sample structures, and technical
contributions.
> *Note:* Fresh-proof / approval-binding semantics (including multi-nonce single-attempt tracking and `approval_binding` records raised on the WIMSE mailing list) are outside the normative scope of `-03` and are tracked for `-04`.

> *Note:* Declarative `field_bindings` extraction semantics (closed argument surface, whitespace-only handling, and prototype-traversal rejection raised in `draft-chambers-agent-tool-gate-01`) are outside the normative scope of `-03` and are tracked for `-04`.

## Related Work and Scope Boundaries {#related-work}

This profile defines the narrow, mechanical, fail-closed Policy Enforcement Point (PEP) layer for cross-runtime delegation chains, sender-constrained proof-of-possession, single-use grant redemption, and revocation freshness. Adjacent drafts own higher-level mandate, ledgering, continuity, and receipt formats.

| Draft / Effort | What It Owns | How This Profile Relates |
|:---|:---|:---|
| draft-ietf-wimse-workload-identity-practices-09 | Workload-identity baseline and authentication practices. | Complementary baseline; stops before consequence-time delegation authorization. |
| draft-sweeney-wimse-credential-delegation-02 | Online Delegation Server (DS) enforcing max_lifetime and cumulative max_subtree bounds via a single-writer ledger. | Architectural split; this profile covers stateless/offline-capable PEPs that fail closed (NEG-13, HTTP 503 could_not_verify) when aggregate state is unavailable. |
| draft-luna-eagf-agent-delegation-semantics-05 | Organizational delegation semantics (purpose, exclusions, cross-delegation bounds, decision_ref). | Mandate layer sitting above this profile's mechanical chain, DPoP, and redemption checks. |
| draft-ni-oauth-batch-authorization-delegation | Pre-allocated per-sub-agent spending limits in authorization_details to avoid shared ledgers. | Complementary budget layer; orthogonal to single-use grant redemption and chain validation. |
| draft-sagiri-agent-accepted-accountability | Continuity for approved helper workloads without re-issuing tokens on owner transfer. | Out of scope here; this profile revokes root token DT_0 on accountable owner transfer (Section 3.5). |
| draft-bu-agentproto-security-principal-binding-10 | Separating human approval evidence from action evidence. | Informative pointer; this profile validates mechanical proof-of-possession and chain attenuation. |
| draft-rosomakho-oauth-txn-challenge and draft-rosenberg-oauth-aauth | Transaction and scope step-up authorization challenges. | Informative pointers for interactive step-up flows outside the pre-execution PEP boundary. |
| draft-carleton-workload-authz-grant-02 (Section 6.1) | Key-set freshness rules (age from last successful fetch, failed refreshes never extend the clock). | Parity reference for Section 3.5 max_status_age and cache-age fail-closed enforcement. |
| draft-leal-portable-proof-01 and ERC-XXXX (VerdictReceipt) | Content-addressed offline decision receipts (ALLOW/DENY/STEP_UP, abstention states). | Conceptually aligned with Gate Decision Records (allow, policy, availability, could_not_verify) without mandating a new receipt format. |
{: #tab-related-work}
