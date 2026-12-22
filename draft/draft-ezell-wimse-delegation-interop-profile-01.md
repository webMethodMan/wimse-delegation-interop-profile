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
* **Parent Linkage (`par_hash`)**: Unpadded `base64url(SHA-256(ASCII(JWS Signing Input)))` of the immediate parent token `DT_{i-1}` (matching `draft-asor-wimse-agent-delegation-chain-04`). Required for every child token `DT_i` (`i > 0`); MUST be omitted on the root token `DT_0`. Legacy references to `parent_hash` in earlier revisions map 1:1 to `par_hash`.
* **Depth Bounds (`del_depth`, `del_max_depth`)**: Integer hop counters aligned with `draft-asor-wimse-agent-delegation-chain-04`. `del_depth` counts delegation hops (`0` for `DT_0`; each child MUST satisfy `del_depth == parent.del_depth + 1`). `del_max_depth` is the maximum permitted hop count for the chain (`child.del_max_depth <= parent.del_max_depth`). The profile concept `max_depth` maps to `del_max_depth`, remaining hops equal `del_max_depth - del_depth`, and leaf enforcement requires `del_depth < del_max_depth` (or `del_depth <= del_max_depth` only where explicitly configured for zero-hop leaf chains, matching `NEG-03`).
* **Redelegation Flag (`allow_redelegation`)**: Profile extension boolean claim controlling whether a workload MAY mint a child token from `DT_i`. If omitted, implementations MUST treat `allow_redelegation` as `false` (fail closed). (See Section 7 regarding registration.)
* **Structured Authority (`authorization_details`)**: Array of `{type, scopes, constraints}` objects evaluated under Section 3.2.

## 2.3. Wire Format and HTTP Header Binding (`WIMSE-Delegation-Chain`)

Implementations transporting a delegation chain over HTTP or MCP Streamable HTTP MUST encode the chain in the `WIMSE-Delegation-Chain` HTTP header field as a strict UTF-8 JSON array of compact JWS strings, encoded using unpadded `base64url` ([RFC4648], Section 5).

* **Ordering and Leaf Equality:** Element `0` MUST be the root delegation token (`DT_0`), and each subsequent element `i` (`1 <= i < n`) MUST be a child token directly derived from element `i - 1`. The final element (`DT_{n-1}`) MUST be **byte-for-byte identical** to the token presented in the `Authorization: DPoP <token>` header so DPoP `ath` binding covers the exact leaf of the verified chain.
* **Forwarding vs. Redelegation:** Transparent intermediaries and relays MUST forward the exact `WIMSE-Delegation-Chain` header string received from upstream without re-encoding or reordering elements. A **redelegating issuer** that mints a new child token `DT_n` MUST decode the upstream array, append `DT_n` without altering any prior element `DT_0 .. DT_{n-1}`, and re-encode the resulting array as unpadded `base64url`.
* **Duplicate, Missing, and Malformed Headers:** Exactly one `WIMSE-Delegation-Chain` header field MUST be present. Missing headers, duplicate header fields, invalid `base64url`, invalid UTF-8, non-array JSON, duplicate array entries (identical JWS strings within the header array), or non-string array entries MUST fail closed with HTTP 400 Bad Request (`urn:ietf:params:wimse:error:invalid-delegation-chain`). Duplicate entries inside a token's `scopes` or `allowed_resources` arrays are evaluated during Step 3 semantic validation (Section 3.2).
* **Fixed Maximum Header Size:** Receivers MUST enforce a maximum serialized `WIMSE-Delegation-Chain` field value length of **16,384 bytes (16 KB)**. Values exceeding 16,384 bytes MUST fail closed with HTTP 431 Request Header Fields Too Large (`urn:ietf:params:wimse:error:header-too-large`) rather than truncating or dropping headers.
* **Validation Order (First Failure Wins):** A PEP receiving a request MUST execute checks in the following order, and the **first failing check** determines the HTTP status, Problem Details response, and audit classification (Section 3.6):
  1. Presence, uniqueness, and 16 KB size check of `WIMSE-Delegation-Chain`, followed by strict `base64url`, UTF-8, and JSON array parsing (including duplicate array entry rejection).
  2. Leaf token byte-for-byte equality between `DT_{n-1}` and `Authorization: DPoP <token>`, plus DPoP proof signature, `htm`, `htu`, `ath`, and leaf `cnf.jkt` binding (Section 3.3).
  3. Chain continuity (`par_hash` linkage, `iat`/`nbf`/`exp`, `iss` trust roots, `aud`, `del_depth`/`del_max_depth`, `allow_redelegation`, and monotonic `authorization_details` attenuation including duplicate `scopes`/`allowed_resources` rejection).
  4. Revocation status freshness and revocation check (Section 3.5).
  5. Single-use grant redemption and action idempotency state machine (Section 3.4).

### Example Request

```http
POST /mcp/tools/write HTTP/1.1
Host: mcp.example.org
Content-Type: application/json
Authorization: DPoP <leaf-grant-token>
DPoP: <dpop-proof-jwt>
WIMSE-Delegation-Chain: <base64url-encoded JSON array [DT_0, DT_1]>
Idempotency-Key: req-9f8e7d6c

{"action_id":"act-001","params":{"path":"org/project-alpha/docs"}}