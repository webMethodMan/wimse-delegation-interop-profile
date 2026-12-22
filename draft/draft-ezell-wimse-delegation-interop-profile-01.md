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
* 2.2. Canonical Delegation Chain Representation
* 3. Interoperability Profile Requirements
* 3.1. Audience and Binding Enforcement
* 3.2. Monotonic Attenuation and Redelegation Bounds
* 3.3. Proof-of-Possession Binding and Trust Anchors
* 3.4. Single-Use Grant Lifecycle and Lost-Response Recovery
* 3.5. Freshness and Revocation Propagation
* 4. Execution Provenance and Audit Correlation
* 5. Conformance Matrix
* 5.1. Positive Conformance Cases
* 5.2. Negative and Edge-Case Conformance Matrix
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
* Signer identity (the entity that minted or forwarded a token) is conflated with holder identity (the runtime authorized to exercise it). While step 7 of `draft-asor-wimse-agent-delegation-chain` specifies fail-closed verification rules for delegation chain validation (and step 8 of `-04` specifies action authorization rather than only wire-level syntax), cross-runtime deployments still require a single deterministic profile mapping those rules onto HTTP status codes, Problem Details error types, and revocation freshness bounds.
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
* **Grant Identifier (jti)**: A unique identifier for a grant token or assertion used for tracking, revocation, and single-use enforcement.

# 2. Architectural Model

## 2.1. Trust Domains and Roles

A cross-runtime delegation flow involves:

* **Initiator / Principal Context**: The human user, policy engine, or root workload originating the task.
* **Delegating and Receiving Runtimes**: Intermediate agents or services that verify incoming grants, optionally attenuate authority, bind proof-of-possession, and forward requests.
* **Target Resource / Tool Server**: The endpoint executing the requested operation after PEP verification.
* **Audit / Provenance Collector**: A downstream sink recording grant chain metadata, PEP decisions, and execution outcomes.

**Trust-Plane / Enforcement-Plane Split:** This profile operates within the enforcement plane and assumes trust-plane establishment (issuer discovery, key distribution, and authoritative resolution) is handled prior to or alongside inline verification. See Sections 10.1.1, 10.5, 10.7, 10.9, and 10.10 of [I-D.tanase-ain-authoritative-resolution] for related discussion of separating authoritative trust-plane resolution from runtime policy enforcement.

## 2.2. Canonical Delegation Chain Representation

When authority passes across multiple hops, each hop in the chain MUST preserve:

* Subject (`sub`) and issuer (`iss`) identifying the receiving workload and issuing authority. In the root delegation token (`DT_0`), `DT_0.sub` MAY use a chain-scoped principal reference resolvable only by the `DT_0` issuer [I-D.molas-agent-principal-refs], provided that issuer tenant and trust domain boundaries are preserved, derived tokens satisfy byte-for-byte equality (`DT_i.sub == DT_0.sub`), and redelegation constraints (`allow_redelegation`, NEG-04) are strictly enforced.
* Unique grant identifier (`jti`) and validity window (`iat`, `nbf`, `exp`).
* Parent linkage (`parent_hash`) binding a child grant to the cryptographic digest of its immediate parent grant, except for a root grant.
* Delegation constraints including maximum remaining hop depth (`max_depth`) and whether further redelegation is permitted (`allow_redelegation`).
* Structured authorization details (`authorization_details` / `scope`) representing the permitted actions and resources, aligned with the (`type`, `scopes`, `constraints`) detail structure rather than ad-hoc resource paths and action strings.

# 3. Interoperability Profile Requirements

## 3.1. Audience and Binding Enforcement

A PEP MUST verify that the target resource server is an intended audience (`aud`) of the presented grant and MUST fail closed with HTTP 403 Forbidden if audience validation fails.

## 3.2. Monotonic Attenuation and Redelegation Bounds

When a child grant is derived from a parent grant:

* The child's permitted `authorization_details` (`type`, `scopes`, `constraints`) MUST be a strict or equal subset of the parent's permitted authority (monotonic attenuation). Widening scope or adding ungranted capabilities MUST be rejected with HTTP 403 Forbidden.
* If the parent grant sets `allow_redelegation` to false, any derived child grant MUST be rejected with HTTP 403 Forbidden.
* The delegation chain length MUST NOT exceed the permitted `max_depth` bound; violations MUST be rejected with HTTP 403 Forbidden. This profile's depth rule is intentionally stricter than step 3 of `draft-asor-wimse-agent-delegation-chain` to ensure deterministic hop-limit enforcement across heterogeneous runtimes.
* The PEP MUST distinguish the grant signer/issuer from the proof-of-possession holder bound to the current request.
* If an offline or stateless PEP receives a delegation chain carrying an aggregate constraint (such as `max_subtree`) that it cannot enforce without shared accounting (or coordinated allocation as described in Section 9.4 of `draft-asor-wimse-agent-delegation-chain`), it MUST NOT silently ignore the constraint or allow execution; it MUST fail closed with HTTP 503 Service Unavailable and Problem Details type `urn:ietf:params:wimse:error:unenforceable-constraint` (NEG-13).

## 3.3. Proof-of-Possession Binding and Trust Anchors

Where DPoP [RFC9449] or equivalent sender-constrained proof is required, the PEP MUST verify the proof signature, freshness, HTTP method and URI binding, access/grant token hash (`ath`) binding, and confirmation key thumbprint (`cnf.jkt`). As a profile constraint for trust anchor and policy mapping, implementations MUST enforce key separation and per-issuer key registration so each hop's signing key is explicitly bound to its registered issuer; any later-token verification gap beyond the registered trust roots is tracked explicitly as an open boundary alongside Section 6.4 of `draft-asor-wimse-agent-delegation-chain-05`.

For MCP Streamable HTTP transports conforming to MCP Revision 2026-07-28 [MCP], protected endpoints MUST advertise RFC 9728 Protected Resource Metadata [RFC9728], including `dpop_signing_alg_values_supported` (including `ES256`) and `dpop_bound_access_tokens_required`. On failure, HTTP 401 Unauthorized challenges MUST include `resource_metadata` and `algs` attributes in the `WWW-Authenticate: DPoP` header. General failure MUST result in HTTP 401 Unauthorized.

**Header Sizing Budget (`WIMSE-Delegation-Chain`):** To prevent silent proxy drops across reverse proxies and MCP Streamable HTTP gateways, the serialized `WIMSE-Delegation-Chain` header SHOULD remain within an operational envelope of 8-16 KB. If a presented chain exceeds the receiver's configured header limit, the PEP SHOULD fail closed with HTTP 431 Request Header Fields Too Large rather than truncating the chain or dropping headers.

## 3.4. Single-Use Grant Lifecycle and Lost-Response Recovery

When a grant is designated as single-use (for example, for high-impact or non-idempotent tool invocations), the PEP or target resource server MUST decouple grant/permission redemption from side-effect/action tracking. Implementations MUST track the grant identifier (`jti`) alongside the discrete action identifier (`action_id`) and transport-level request/operation identifier (`request_id` or `operation_id`) across a three-state lifecycle rather than treating every repeat presentation as an identical replay error:

* **IN_FLIGHT**: Entered atomically prior to invoking the downstream operation. While a `jti` is in `IN_FLIGHT`, concurrent or retry attempts with the same `jti` MUST NOT execute the downstream operation a second time.
* **COMMITTED**: Entered atomically once the downstream operation completes, recording the commitment state and a deterministic outcome digest (and, where safe for idempotent response recovery, a cached outcome status or receipt reference).
* **ABORTED**: Entered if execution fails prior to commitment or if an `IN_FLIGHT` lease expires without commitment, allowing clean accounting without phantom commitment.

**Ambiguous-Outcome Retry Distinction:**

Distributed workflows can lose a worker's response after a side effect is committed, drop connectivity while downstream execution is in progress, or halt before the provider call is dispatched. Implementations MUST differentiate between request-level ambiguity and action-level ambiguity and handle both post-call and pre-call uncertainty recovery scenarios:

* **Confirmed Replay (NEG-10a)**: If the `jti` is already in the `COMMITTED` state and the request is a replay outside an authorized recovery context (or targets a non-replayable operation), the PEP MUST reject the request fail-closed with HTTP 403 Forbidden and Problem Details type `urn:ietf:params:wimse:error:grant-replayed`.
* **Post-Dispatch Lost-Response Uncertainty (NEG-10b)**: When a worker's response is lost or dropped after invoking the downstream provider (or before the gate records the outcome), subsequent presentations MUST NOT re-execute the side effect. Retries presenting the original request/operation ID MUST receive HTTP 409 Conflict (or HTTP 503 Service Unavailable with a `Retry-After` header) and Problem Details type `urn:ietf:params:wimse:error:operation-in-flight`. Retries for the same single-use action under a new or alternative request ID MUST receive HTTP 409 Conflict (or HTTP 503 Service Unavailable with a `Retry-After` header) and Problem Details type `urn:ietf:params:wimse:error:action-in-flight`.
* **Pre-Dispatch Uncertainty and Provider Reconciliation (NEG-10c)**: When a worker halts or fails prior to or during dispatch, the gate MUST perform provider reconciliation according to the following deterministic rules:
  * If the downstream provider confirms acceptance or execution, the gate MUST transition the action to `COMMITTED` and subsequent recovery checks MUST observe the settled outcome without duplicating the action.
  * If the worker stopped prior to invoking the provider and the provider authoritatively confirms non-execution, the gate MUST transition the action to `ABORTED` and MUST require fresh approval and a new grant rather than allowing re-use of the single-use grant without re-authorization (returning HTTP 403 Forbidden).
  * If the downstream provider cannot confirm whether execution occurred, the action state MUST remain open and unresolved (`IN_FLIGHT` / `AMBIGUOUS`) returning HTTP 409 Conflict or HTTP 503 Service Unavailable with a `Retry-After` header rather than guessing or prematurely aborting.

## 3.5. Freshness and Revocation Propagation

A PEP MUST reject expired grants (`exp` past current time within configured skew) with HTTP 401 Unauthorized.

For each referenced status list the PEP MUST validate the signature, required claims, list URI binding and key authority under the current trust policy. These rules apply the status check in Section 6.5 of [I-D.asor-wimse-agent-delegation-chain] to the profile.

* A PEP MUST enforce every applicable deadline. It MUST have a list `exp` or a configured `max_status_age`, or both. It MUST exclude a list whose `iat` exceeds `now` plus the stated clock tolerance. Tolerance never extends a deadline. It MUST require `now < exp` when present and `0 <= now - iat < max_status_age` when configured, using the list's `iat`. For a cached answer it MUST also require `now < resolved_at + ttl`, using a configured finite reuse interval when `ttl` is absent. Without either reuse bound it MUST NOT reuse that copy. An answer is cached for every check except the one for which it was retrieved. Only successful retrieval advances `resolved_at`. A cache read, transfer, restart or failed refresh does not. Retrieving the same token cannot extend its `exp` or its issuance-age limit.
* For the same trusted Status Issuer and list URI, a later `iat` within the allowed future-clock tolerance supersedes an earlier one once signature, required claims, URI binding and key authority have been validated. The PEP MUST apply this ordering even if the newer list has expired or lacks the requested index. Expiry or eviction MUST NOT reinstate the earlier list. Key rotation alone does not change the Status Issuer. Equal `iat` values and retrieval order do not establish precedence. If usable entries disagree and no trusted rule orders them, status is unknown.
* While relying on a list the PEP MUST retain the Status Issuer, URI and `iat` of each discarded token that counts for ordering. A pre-restart or transferred cached token MUST be excluded unless accompanied by the complete record for that scope as of restart or transfer, including an explicit empty record when nothing was discarded. This applies on first use of a transferred token, too.
* If no usable candidate remains, the PEP MUST attempt retrieval from a trusted URI within the decision deadline. A previous attempt for that URI in this check counts. A prohibited or unavailable path counts as failure. A successful response MUST be evaluated under the same rules.
* A selected `VALID` entry satisfies only that status check. The PEP MUST deny if any applicable status is revoked or unknown. The first such finding in root-to-leaf order determines the ASOR status name. The profile selects the HTTP response as follows. The response MUST NOT identify the hop.
* If a current, authoritative assertion establishes revocation at any hop (including an applicable `INVALID` or `SUSPENDED` entry, whether cached or refreshed), the PEP MUST return HTTP 401 Unauthorized with a DPoP `invalid_token` challenge [RFC9449] and record `outcome_class = policy` and `reason_code = revoked`. It MUST NOT record suspension as permanent revocation. An expired suspension does not establish current suspension.
* If status remains unknown and no current revocation has been established, the PEP MUST fail closed with HTTP 503 Service Unavailable and `outcome_class = availability`. The PEP MUST use `status_unknown` for incomplete ordering history, an excluded older token with no usable successor, unordered conflicting usable values or an unmapped value. Otherwise the PEP MUST use `revocation_unreachable` for a required lookup blocked by unreachability or timeout, `revocation_stale` for a missed freshness deadline without a usable replacement, and `status_unknown` for any other unresolved status. Record the retrieval outcome separately. These reason codes are profile diagnostics for the ASOR `status_unknown` outcome.

# 4. Execution Provenance and Audit Correlation

Every PEP decision (allow, deny, hold, or fail-closed) and subsequent execution outcome SHOULD emit a structured audit record containing the chain `jti` values, `parent_hash` / `par_hash` links, holder `cnf.jkt`, PEP decision reason, and an outcome correlation identifier so downstream auditors can reconstruct exact authority and side-effect history. Keeping correlation identifiers outside the core delegation token draft and binding each token's `jti` and `par_hash` to the gate decision in this profile aligns with the record layout in Section 4.7 of `draft-gilda-audit-agent-audit-record`. Gate Decision Records MUST distinguish `outcome_class = could_not_verify` (`reason_code = unenforceable_constraint`) from policy denials (`outcome_class = policy`) and infrastructure outages (`outcome_class = availability`), ensuring audit systems clearly differentiate "denied because invalid" from "denied because unchecked."

**Receipt Schema Alignment (`nti-spec` / `INCONCLUSIVE`):** When emitting or validating conformance receipts using the `nti-spec` JSON schema in `conformance/schema/` (including canonicalization hardening), implementations SHOULD align gate-decision and receiver-observation ambiguity states with the schema's fail-closed `INCONCLUSIVE` verdict: `outcome_class = could_not_verify`, unresolved `availability` errors (`revocation_stale`, `revocation_unreachable`, `status_unknown`), and `receiver_observation` `outcome = unverified` MUST NOT be promoted to pass/allow verdicts.

# 5. Conformance Matrix

## 5.1. Positive Conformance Cases

Implementations SHOULD pass valid baseline flows:

* **POS-01**: Valid single-hop or multi-hop attenuated grant chain with matching `aud`, valid `parent_hash` chain, within `max_depth`, and valid DPoP proof succeeds and emits correlated audit event.
* **POS-02**: Single-use grant with a fresh `jti` transitions `IN_FLIGHT -> COMMITTED` once and executes the target operation once.
* **POS-03**: Post-dispatch lost-response recovery resolves via provider reconciliation, settling the action to `COMMITTED` with zero duplicate side effects and returning the cached execution receipt. Implementations MUST enforce the signed-answer binding control and `DT_0` `client_id` seed alignment so reconciled responses remain cryptographically bound to the original request and root grant.
* **POS-04** tests an otherwise usable list issued 299 seconds ago and retrieved 279 seconds ago with `max_status_age = 300`. POS-06 checks coincident clocks at 299 seconds. The companion cache-transfer control uses an established first use, a trusted resolver's original retrieval time and a complete record of no discarded lists.

## 5.2. Negative and Edge-Case Conformance Matrix

Conformant PEPs MUST handle the following cases deterministically.

**Receiver Observation Rule:** For zero-arrival assertions on denied requests, the test harness MUST identify the protected ingress, bind every delivery attempt across all applicable paths (direct and retry) from before submission through a justified delivery/retry deadline, and SHOULD verify visibility with a separate positive control. One matching arrival refutes zero arrivals even if another path has a gap or if a reviewer observes an unattributed record first (for example, one confirmed `C1` arrival refutes a zero-`C1`-arrival claim). If no arrival is observed on the target claim and path coverage cannot be established (for example, seeing only a `C2` arrival with incomplete coverage leaves `C1` unverified), the harness MUST report the assertion as `unverified` and MUST NOT award a pass.

### 5.2.1. Recomputable receiver_observation Evidence Bundle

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

**Non-WIMSE Gap Mapping Note (ASIN-HHC Caveat):** ASIN-HHC is not a WIMSE implementation and claims no WIMSE conformance or interoperability. Until receiver-side fields (path-level completeness, receiver-side denial time and reason vocabulary, observation deadline, and arrival-log completeness) are supplied by the receiver itself, ASIN-HHC hash-chained ledger evidence is graded `unverified` for `receiver_observation` purposes.

| Case ID | Condition | Outcome | Reason Code | HTTP |
| :--- | :--- | :--- | :--- | :--- |
| NEG-01 | Non-monotonic scope/capability widen | DENY | `scope_widened` | 403 |
| NEG-02 | Broken `parent_hash` chain link | DENY | `invalid_parent_hash` | 403 |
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
| NEG-10c | Pre-dispatch worker halt with uncertain outcome: remains open/unresolved while pending; settled to `ABORTED` requiring re-auth (403) if provider confirms non-execution | HOLD / AMBIGUOUS / DENY | `operation-in-flight` / `reauth_required` | 409 / 503 / 403 |
| NEG-11 | Current authoritative INVALID or SUSPENDED entry at any hop | DENY | `revoked` | 401 |
| NEG-12 | No usable status by the deadline. Test list ages 300 and 301 against a 300-second limit, reachability, supersession, missing history, conflict and unmapped values separately. | FAIL-CLOSED | `revocation_stale` / `revocation_unreachable` / `status_unknown` per Section 3.5 | 503 |
| NEG-13 | Unenforceable aggregate constraint (e.g., `max_subtree`) at an offline/stateless PEP | FAIL-CLOSED | `unenforceable_constraint` | 503 |

For the restart controls, keep the older list within all its own deadlines. Compare a retained discard record with a missing record after the same restart. Both exclude the older list for different reasons. For suspension, keep both lists in the cache and compare the last second before the newer list expires with the instant of expiry, with no usable replacement.

# 6. Security Considerations

Separating confirmed replay (NEG-10a, `grant-replayed`) from in-flight or ambiguous retries (NEG-10b, `grant-in-flight`) prevents both duplicate side effects and misleading failure signals during network or worker response loss. Implementations MUST ensure state transitions between `IN_FLIGHT`, `COMMITTED`, and `ABORTED` are atomic and bound to authenticated grant/holder context so unauthenticated probing cannot enumerate grant execution states.

# 7. IANA Considerations

This document makes no requests of IANA.

# 8. References

## 8.1. Normative References

* **[RFC2119]** Bradner, S., "Key words for use in RFCs to Indicate Requirement Levels", BCP 14, RFC 2119, DOI 10.17487/RFC2119, March 1997, <https://www.rfc-editor.org/info/rfc2119>.
* **[RFC8174]** Leiba, B., "Ambiguity of Uppercase vs Lowercase in RFC 2119 Key Words", BCP 14, RFC 8174, DOI 10.17487/RFC8174, May 2017, <https://www.rfc-editor.org/info/rfc8174>.
* **[RFC9449]** Fett, D., Campbell, B., Tonge, J., Bradley, J., and H. Tschofenig, "OAuth 2.0 Demonstrating Proof-of-Possession (DPoP)", RFC 9449, DOI 10.17487/RFC9449, September 2023, <https://www.rfc-editor.org/info/rfc9449>.
* **[RFC9728]** Jones, M., Campbell, B., and D. Waite, "OAuth 2.0 Protected Resource Metadata", RFC 9728, DOI 10.17487/RFC9728, 2026, <https://www.rfc-editor.org/info/rfc9728>.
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
* **[I-D.asor-wimse-agent-delegation-chain]** Asor, R., "WIMSE Agent Delegation Chain", Work in Progress, draft-asor-wimse-agent-delegation-chain-05.
* **[I-D.gilda-audit-agent-audit-record]** Gilda, et al., "Agent Audit Record Format", Work in Progress, draft-gilda-audit-agent-audit-record.
* **[EMILIA]** Schrock, I., "EMILIA Protocol: Execution Management, Idempotency, and Lifecycle Interoperability for Agents", Work in Progress, 2026.

# Appendix A. Changes from -00 to -01

* Refined single-use grant error handling by separating confirmed replay (NEG-10a, HTTP 403, `urn:ietf:params:wimse:error:grant-replayed`) from request-level post-dispatch in-flight retry (NEG-10b, HTTP 409/503, `urn:ietf:params:wimse:error:operation-in-flight` / `urn:ietf:params:wimse:error:action-in-flight`) and pre-dispatch worker halt / non-execution verification (NEG-10c, HTTP 409/503/403), incorporating use cases contributed via EMILIA Protocol.
* Expanded Section 3.4 to decouple grant redemption from side-effect action tracking, defining provider reconciliation rules for confirmed execution, authoritative non-execution with re-authorization requirements, and unresolved provider states.
* Updated Problem Statement, Audit Correlation, and Security Considerations to reflect ambiguous-outcome state tracking.
* Incorporated unenforceable aggregate constraint handling (NEG-13, HTTP 503, `outcome_class = could_not_verify` / `reason_code = unenforceable_constraint`) for stateless or offline PEPs, alongside coordinated allocation references to `draft-asor-wimse-agent-delegation-chain` Section 9.4.
* Aligned Section 3.5 freshness semantics with `draft-asor-wimse-agent-delegation-chain` Section 6.5: anchored `max_status_age` to the status list's `iat`, changed freshness eligibility to the half-open interval `[0, max_status_age)` (treating `age == max_status_age` as unusable), applied all configured and signed deadlines, specified cache continuity across restart and transfer, and distinguished `status_unknown` (conflicts/unmapped values) from `revocation_unreachable` and explicit `revoked` reason codes in the conformance matrix.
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