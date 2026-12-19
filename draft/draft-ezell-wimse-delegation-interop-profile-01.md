---
submissiontype: IETF
title: "Interoperability Profile for Cross-Runtime Agentic Delegation and Execution Provenance"
abbrev: "WIMSE Delegation Interop Profile"
docname: draft-ezell-wimse-delegation-interop-profile-01
category: info
ipr: trust200902
area: Security
workgroup: Workload Identity in Multi System Environments
keyword:
  - WIMSE
  - Agentic Delegation
  - Zero Trust
  - Pre-Execution Gate
  - Audit Correlation
stand_alone: yes
pi:
  toc: yes
  sortrefs: yes
  symrefs: yes

author:
  - fullname: Theo Ezell
    initials: T.
    surname: Ezell
    organization: Ezell Applied Intelligence
    email: theo.ezell@gmail.com
    uri: https://www.webmethodman.com
  - fullname: Mikhail Sergeev
    initials: M.
    surname: Sergeev
    email: mikhailsergeev369@gmail.com

normative:
  RFC2119:
  RFC6750:
  RFC8174:
  RFC8693:
  RFC8785:
  RFC9396:
  RFC9449:
  RFC9457:
  RFC9728:
  I-D.asor-wimse-agent-delegation-chain:
  MCP:
    title: "Model Context Protocol Specification (Revision 2026-07-28)"
    target: https://modelcontextprotocol.io/specification/2026-07-28
    date: 2026-07-28
  A2A:
    title: "Agent2Agent (A2A) Protocol Specification v1.0.0"
    target: https://a2a-protocol.org/v1.0.0/specification/
    date: 2026-03-12

informative:
  I-D.hulea-wimse-agent-mandate:
  I-D.gilda-audit-agent-audit-record:
  I-D.ietf-oauth-status-list:
  I-D.ietf-oauth-identity-chaining:
  I-D.ietf-wimse-identifier:
  I-D.molas-agent-principal-refs:
  I-D.tanase-ain-authoritative-resolution:
  I-D.bu-agentproto-security-principal-binding:
  EMILIA:
    title: "EMILIA Protocol: Execution Management, Idempotency, and Lifecycle Interoperability for Agents"
    author:
      - fullname: Iman Schrock
        initials: I.
        surname: Schrock
    date: 2026

---

--- abstract

Workload Identity in Multi System Environments (WIMSE) and related OAuth specifications define cryptographic primitives for workload authentication, attenuated delegation chains, cross-domain mandates, and authorization audit records. However, enterprise and operational deployments spanning heterogeneous agent runtimes, Model Context Protocol (MCP) servers, Agent-to-Agent (A2A) connectors, industrial edge gateways, and API gateways require consistent rules for combining these primitives at runtime execution boundaries.

This document specifies an operational interoperability profile for cross-runtime agentic delegation over HTTP-based transports. It defines strict trust-anchor separation between workload identity providers and grant-signing authorities, per-hop cryptographic verification and monotonic attenuation rules, single-use grant lifecycle state handling (including lost-response and pre-dispatch halt recovery), fail-closed verification under bounded revocation-cache staleness, versioned HTTP transport bindings for MCP and A2A, provisional execution-provenance correlation, and a deterministic conformance test matrix.

--- middle

# Introduction {#sec-intro}

Autonomous software agents routinely decompose tasks across multiple hops. A user-facing orchestrator delegates a subtask to a specialized planner or worker agent, which in turn invokes an external tool endpoint (such as an MCP server, industrial control gateway, or enterprise API) across a separate runtime or administrative boundary.

Unlike deterministic API clients that follow predefined state machines, autonomous agents introduce three non-functional realities into enterprise environments:

1. **Non-Deterministic Execution Paths** -- Agents dynamically select and chain tool invocations based on probabilistic reasoning rather than fixed control flows.
2. **Machine-Speed Blast Radiuses** -- An unconstrained or confused agent can execute unauthorized mutating operations across backend systems before human operators or asynchronous monitoring can intervene.
3. **State Drift Across Multi-Turn Contexts** -- Passing unverified user context, session identifiers, or prompt-level assertions across hops allows intent and authority to diverge, creating confused-deputy and privilege-escalation risks.

Prompt-level content filters evaluate what a model said, not whether the resulting tool invocation is cryptographically authorized. Post-hoc observability records what went wrong after the fact, but cannot undo an unauthorized side effect. Enforcing governance requires deterministic, fail-closed isolation at the exact moment of tool invocation (`T=0`), insulating core enterprise services from agentic volatility behind a boundary that verifies cryptographic proof of authority rather than caller assertions.

Active Internet-Drafts -- including {{I-D.asor-wimse-agent-delegation-chain}}, {{I-D.hulea-wimse-agent-mandate}}, and {{I-D.gilda-audit-agent-audit-record}} -- define core delegation-chain, cross-domain mandate, and authorization audit-record structures. However, four operational gaps remain between wire-level syntax verification and deterministic runtime enforcement across heterogeneous deployments:

1. **Multi-Issuer Trust-Anchor and Policy Mapping** -- Verifiers operating across enterprise and partner domains must map validated grant issuers (`iss`) and principals (`sub`) to locally permitted `authorization_details` ({{RFC9396}}), while strictly decoupling workload authentication keys from grant-signing authority keys.
2. **Single-Use Grant Lifecycle and Lost-Response Ambiguity** -- Distributed worker runtimes frequently encounter lost responses after downstream invocation or pre-dispatch worker halts; single-use grant enforcement must distinguish confirmed replays from in-flight retries and reconcile provider outcomes without duplicate side effects.
3. **Fail-Closed Verification Under Revocation Freshness Trade-Offs** -- Multi-hop agent workflows frequently cache revocation metadata (such as {{I-D.ietf-oauth-status-list}}) to avoid identity-provider round trips on every tool invocation, requiring explicit rules on maximum cache staleness, inclusive age boundaries, and fail-closed behavior when status metadata is expired or unreachable.
4. **Execution Provenance and Audit Correlation** -- A valid delegation chain proves that authority was issued under stated constraints, not that a pre-execution policy gate permitted the action or what downstream side effects occurred. Standardized correlation identifiers and outcome classes are required to bind grant lineage to gate decisions and observed tool outcomes without custom log reconstruction.

This profile does not introduce a competing token syntax. Instead, it constrains how existing WIMSE, OAuth, and workload identity mechanisms compose at HTTP pre-execution policy gates so that inline enforcers and downstream auditors inspect the same verifiable contract.

## Requirements Language {#sec-req-lang}

{::boilerplate bcp14}

# Terminology and Architecture Model {#sec-arch}

This document uses the terms Delegation Chain (`DT_0, DT_1, ..., DT_n`), `sub`, `client_id`, `aud`, `jti`, `del_depth`, `del_max_depth`, `allow_redelegation`, `par_hash`, `authorization_details` (of type `"agent_delegation"`), and `cnf` as defined in {{I-D.asor-wimse-agent-delegation-chain}} and {{RFC9396}}. Additional terms used in this profile are defined below:

Principal:
: The originating human user or governing organizational entity (`sub`) on whose behalf a delegation chain is initiated. The value of `sub` remains invariant across every hop in the chain.

Acting Agent:
: The software workload (`client_id`, which MAY carry a workload identifier per {{I-D.ietf-wimse-identifier}}) holding and exercising a specific Delegation Token `DT_i` at hop `i`.

Delegation Authority:
: A trusted issuer (`iss`) explicitly configured by local policy to sign root delegation grants (`DT_0`) and attenuated sub-grants (`DT_i`).

Workload Identity:
: Cryptographic proof of a workload's runtime identity (such as a SPIFFE Verifiable Identity Document or mutual TLS client certificate) used to authenticate transport channels, strictly distinct from Delegation Authority signing credentials.

Pre-Execution Policy Gate:
: An inline HTTP enforcement boundary positioned in front of a protected tool, MCP server, or downstream API that validates the full delegation chain, evaluates local authorization policy, and blocks unauthorized requests before downstream execution occurs.

Monotonic Attenuation:
: The invariant that every hop `i > 0` in a delegation chain MUST possess an effective scope (`authorization_details`), depth ceiling (`del_max_depth`), redelegation permission (`allow_redelegation`), and expiration (`exp`) that is a subset (not necessarily proper) of hop `i - 1`, per the typed subsumption rules of {{I-D.asor-wimse-agent-delegation-chain}}.

~~~
+----------------+    +----------------+    +----------------+
|   Principal    |--->|    Agent A     |--->|    Agent B     |
| (User/Policy)  |    |  (DT_0 Grant)  |    |  (DT_1 Grant)  |
+----------------+    +----------------+    +----------------+
                                                    |
                                      [HTTP: DT_0..DT_n + DPoP]
                                                    v
+----------------+    +----------------+    +----------------+
| Tamper-Evident |<---| Pre-Execution  |--->| Protected Tool |
| Audit Records  |    |  Policy Gate   |    |  (MCP / API)   |
+----------------+    +----------------+    +----------------+
                              |
                              +---> [FAIL-CLOSED DENY (0 calls)]
~~~
{: #fig-architecture title="Cross-Runtime Delegation and Pre-Execution Gate Model"}

# Trust-Anchor Separation and Policy Binding {#sec-trust}

## Strict Separation of Workload Identity and Grant Signing {#sec-trust-sep}

A Pre-Execution Policy Gate MUST maintain separate trust stores for Workload Identity verification and Delegation Authority signature verification.

1. **No Key-Role Overlap** -- A workload's runtime identity credential (e.g., an X.509 or JWT SVID) authenticates the caller's transport channel, but MUST NEVER be accepted as a Delegation Authority signing key. Every token `DT_i` in a delegation chain MUST be signed by a key registered in the gate's Trusted Delegation Authority (TDA) trust store.
2. **Signer Versus Holder Separation** -- Holding the DPoP key bound in `DT_i.cnf` proves the caller is the authorized presenter of `DT_i`; it does not confer authority to sign a child token `DT_{i+1}`. Attenuated child tokens MUST be minted and signed by a registered Delegation Authority.

## Domain-Scoped Trusted Delegation Authority Configuration {#sec-tda-config}

Verifiers operating across enterprise or partner boundaries rarely rely on a single monolithic issuer. A Pre-Execution Policy Gate MUST evaluate every delegation chain against an explicit, out-of-band Trusted Delegation Authority (TDA) policy table that maps each trusted `iss` to:

- **Verification Keys and Accepted Algorithms** -- Authoritative public keys (pinned JWKS or trust anchors) and the explicit set of locally accepted JWS signing algorithms permitted for that `iss`.
- **Maximum Permitted Scope Ceiling** -- The upper bound of `authorization_details` resource namespaces, actions, and numeric constraints that `iss` is authorized to delegate within the verifier's domain.
- **Principal Domain Constraints** -- Optional restrictions binding which `sub` namespaces or tenant realms the `iss` may represent.
- **Depth Ceiling** -- The maximum `del_max_depth` accepted from that issuer, overriding any larger value asserted in `DT_0`.

If `DT_0.iss` or any child `DT_i.iss` is absent from the TDA table, uses a JWS algorithm not in the issuer's accepted set, or asserts capabilities exceeding the issuer's configured scope ceiling, the gate MUST reject the request before evaluating downstream business policy.

## Hop-by-Hop Monotonic Verification {#sec-monotonic}

Before forwarding a request to a protected tool or API, the Pre-Execution Policy Gate MUST walk the delegation chain from root (`DT_0`) to leaf (`DT_n`) and verify every invariant below:

1. **Per-Hop Signature and Algorithm Verification** -- The gate MUST verify the JWS signature of **every** token `DT_i` (`0 <= i <= n`). For each `DT_i`, the gate MUST resolve `DT_i.iss` in the TDA policy table, verify that the JWS `alg` header is in that issuer's locally accepted algorithm set, and verify the signature against that issuer's registered public keys.
2. **Cryptographic Lineage (`par_hash`)** -- For each `i > 0`, the gate MUST compute the SHA-256 digest of `DT_{i-1}`'s JWS Signing Input and compare it in constant time against `DT_i.par_hash` per {{I-D.asor-wimse-agent-delegation-chain}}. Any mismatch MUST fail closed with HTTP `403 Forbidden` (`NEG-02`).
3. **Chain Depth, Redelegation Bounds, and Principal Invariance** -- `DT_0.del_depth` MUST equal `0`, and each `DT_i.del_depth` MUST equal `i`. Consistent with {{I-D.asor-wimse-agent-delegation-chain}}, chain depth MUST satisfy `n < effective_max_depth`, where `effective_max_depth` is the lesser of `DT_0.del_max_depth` and the TDA policy's depth ceiling (`NEG-03`). Furthermore, for every `i > 0`:
   - If `DT_{i-1}.allow_redelegation` is `false`, any derived child token `DT_i` MUST be rejected with HTTP `403 Forbidden` (`NEG-04`).
   - If `DT_i.del_max_depth` is present, it MUST satisfy `DT_i.del_max_depth <= DT_{i-1}.del_max_depth` and `i < DT_i.del_max_depth`.
   - `DT_0.sub` MUST be a non-empty string, and every `DT_i.sub` MUST be byte-for-byte identical to `DT_0.sub`.
4. **Complete Typed Monotonic Attenuation** -- For every `i > 0`, `DT_i.authorization_details` MUST be a subset (not necessarily proper) of `DT_{i-1}.authorization_details`, evaluated using the full typed-subsumption algorithm defined in {{I-D.asor-wimse-agent-delegation-chain}}. Specifically:
   - Resource paths, actions, and set memberships (`one_of`) MUST narrow or remain equal (`NEG-01`).
   - Numeric upper bounds (`max`, `max_lifetime`, `max_subtree`) MUST tighten downward or remain equal, and numeric lower bounds (`min`) MUST tighten upward or remain equal.
   - **Unknown Constraints** -- If a token carries a constraint type or extension parameter unrecognized by the gate, the gate MUST fail closed rather than ignoring it.
   - **Stateful and Cumulative Limits (`NEG-13`)** -- Where a grant carries aggregate subtree limits (such as `max_subtree`), an offline or stateless gate cannot independently verify cumulative consumption across sibling branches without shared accounting. Gates MUST either enforce shared stateful accounting across the gate tier or fail closed with HTTP `503 Service Unavailable`, Problem Details type `urn:ietf:params:wimse:error:unenforceable-constraint`, and audit classification `outcome_class: "could_not_verify"` (`reason_code: "unenforceable_constraint"`), rather than silently ignoring the limit.
5. **Temporal Monotonicity** -- For every `i`, `nbf` (if present) MUST satisfy `nbf <= now < exp` within configured clock-skew tolerance (`NEG-09`), and `DT_i.exp <= DT_{i-1}.exp`.
6. **Holder Proof-of-Possession (`cnf`)** -- Consistent with {{I-D.asor-wimse-agent-delegation-chain}}, the presenter of `DT_n` MUST prove possession of the key bound in `DT_n.cnf` via a valid DPoP proof ({{RFC9449}}) tied to the specific HTTP request method (`htm`) and target URI (`htu`) (`NEG-06`), with `ath` matching the base64url SHA-256 digest of `DT_n` (`NEG-07`) and replay protection on the DPoP `jti`. (Mutual TLS MAY be used for transport security, but mTLS-based `cnf` binding and non-HTTP PoP bindings are out of scope for this version of the profile.)
7. **Leaf Audience Binding (`aud`)** -- `DT_n.aud` MUST match the canonical identifier of the receiving Pre-Execution Policy Gate or target protected tool endpoint (`NEG-05`).

## Cross-Domain Federation Boundaries {#sec-federation}

When a delegation chain crosses an organizational or administrative trust boundary (as addressed in {{I-D.hulea-wimse-agent-mandate}} and {{I-D.ietf-oauth-identity-chaining}}), the receiving domain's Pre-Execution Policy Gate MUST NOT transitively trust upstream issuers. Cross-domain authority MUST be established either through explicit TDA federation entries with domain-bounded scope ceilings or via an inline token/mandate exchange ({{RFC8693}}) at the domain ingress gateway.

# Fail-Closed Verification, Single-Use Lifecycle, and Revocation Freshness {#sec-fail-closed}

## Mandatory Fail-Closed Semantics and HTTP Wire Error Separation {#sec-wire-errors}

A Pre-Execution Policy Gate MUST operate fail-closed. If any verification check in {{sec-trust}}, single-use lifecycle check in {{sec-single-use}}, or revocation check in {{sec-revocation}} fails or yields an indeterminate result, the gate MUST reject or hold the request prior to invoking the downstream tool and MUST emit a structured audit record ({{sec-audit}}).

Across all HTTP transport bindings defined in {{sec-bindings}}, caller-facing wire errors MUST separate **authorization/policy failures**, **availability failures**, and **unverifiable constraint failures** using {{RFC9457}} (Problem Details for HTTP APIs):

- **Policy Failures (`outcome_class: "policy"`)** -- MUST return HTTP `401 Unauthorized` or `403 Forbidden` with standard OAuth/DPoP error parameters ({{RFC6750}}, {{RFC9449}}, e.g., `invalid_token`, `insufficient_scope`, or `invalid_dpop_proof`). Gates SHOULD return uniform coarse-grained wire errors without disclosing which internal hop or verification step failed, preventing verification-oracle leaks while recording the exact fine-grained `reason_code` in the internal audit log.
- **Availability Failures (`outcome_class: "availability"`)** -- When a request is rejected fail-closed due to an infrastructure outage (such as an unreachable revocation status endpoint or expired status cache), the gate MUST return HTTP `503 Service Unavailable` with an {{RFC9457}} Problem Details body (and MAY include a `Retry-After` header) rather than misreporting the outage as an authorization failure.
- **Unverifiable Constraints (`outcome_class: "could_not_verify"`)** -- When an offline or stateless gate encounters an aggregate constraint (such as `max_subtree`) that it cannot verify locally without shared accounting (`NEG-13`), it MUST fail closed with HTTP `503 Service Unavailable` and Problem Details type `urn:ietf:params:wimse:error:unenforceable-constraint`, distinguishing `"denied because unchecked"` from `"denied because invalid"` (`policy`) or `"denied because unreachable"` (`availability`).

### Header Size Budget and Compact Reference Fallback {#sec-header-budget}

Multi-hop `WIMSE-Delegation-Chain` headers grow with delegation depth and may exceed intermediate HTTP proxy, load balancer, or origin server field-size limits (commonly 8 KiB to 16 KiB across total request headers). To preserve interoperability without silently truncating lineage:

- **Header Budget** -- Implementations SHOULD track the serialized byte length of the `WIMSE-Delegation-Chain` header (and total request header block) prior to dispatch. Deployments operating beyond shallow chains SHOULD enforce an explicit deployment-configured byte budget.
- **Compact Reference Fallback** -- Where supported by both caller and resource server, a caller whose serialized chain would exceed the configured budget MAY transmit a compact, integrity-bound reference (for example, a digest-addressed chain URI or pre-negotiated reference handle) instead of the inline chain, provided the verifier resolves and cryptographically verifies the full parent-to-leaf chain before authorization. The resolved chain MUST match the exact chain digest checked by the `par_hash` walk; unresolved, tampered, mismatched, or expired references MUST fail closed.
- **HTTP `431` Fail-Closed Handling** -- If a proxy or resource server rejects a request with HTTP `431 Request Header Fields Too Large` because the `WIMSE-Delegation-Chain` header exceeds its limit, the caller MUST NOT strip, truncate, or drop intermediate delegation tokens to retry. Unless an authenticated compact reference fallback is explicitly supported, the caller MUST treat the rejection as a terminal transport failure and surface Problem Details type `urn:ietf:params:wimse:error:chain-too-large` (`outcome_class: "availability"`).

## Single-Use Grant Lifecycle and Lost-Response Recovery {#sec-single-use}

When a leaf grant `DT_n` is designated as single-use (for example, for high-impact or non-idempotent tool invocations), the Pre-Execution Policy Gate or target resource server MUST decouple grant/permission redemption from side-effect/action tracking (consistent with {{EMILIA}}). Implementations MUST track the grant identifier (`jti`) alongside the discrete action identifier (`action_id`) and transport-level request/operation identifier (`request_id` or `operation_id`) across an atomic three-state lifecycle rather than treating every repeat presentation as an identical replay error:

- **`IN_FLIGHT`** -- Entered atomically prior to invoking the downstream operation. While an action is `IN_FLIGHT`, concurrent or retry attempts MUST NOT execute the downstream operation a second time.
- **`COMMITTED`** -- Entered atomically once the downstream operation completes, recording the commitment state and a deterministic outcome digest (and, where safe for idempotent response recovery, a cached outcome status or receipt reference).
- **`ABORTED`** -- Entered when pre-commit failure or authoritative provider non-execution is confirmed, preventing duplicate execution while requiring fresh authorization for single-use grants.

### Reservation Preconditions for `ABORTED` Transitions

A reservation or delegation grant (`jti`) MUST NOT transition to `ABORTED` unless its lifecycle state and prior admission preconditions are satisfied:

- **Active or Unsettled Precondition** -- Only a grant currently in `IN_FLIGHT` (or an eligible pre-commit reservation state prior to final `COMMITTED` settlement) MAY transition to `ABORTED`. A grant already in `COMMITTED` is terminal and MUST NOT be moved to `ABORTED`; a grant already in `ABORTED` remains `ABORTED` idempotently without re-triggering side effects.
- **Prior Admission and Binding Check** -- An abort transition MUST bind to the same grant identifier (`jti`), chain/parent reference, and audience/scope context as the original reservation or `IN_FLIGHT` admission. Unmatched or unauthenticated abort assertions MUST be rejected (fail-closed) rather than silently altering reservation state.
- **No Side-Effect Claim Without Evidence** -- Transitioning a reservation to `ABORTED` records that the reservation or attempted action did not commit under that grant; it does not by itself prove zero receiver arrivals or absence of external execution unless paired with verified execution and receiver-observation evidence under Section 7.

To prevent unauthenticated state enumeration, single-use lifecycle states MUST only be evaluated and disclosed after cryptographic signature and `DT_n.cnf` holder verification succeed. Implementations MUST differentiate between confirmed replay, post-dispatch lost-response retries, and pre-dispatch worker halts:

1. **Confirmed Replay (`NEG-10a`)** -- If `DT_n.jti` is already in the `COMMITTED` state and the request is a replay outside an authorized recovery context (or targets a non-replayable operation), the gate MUST fail closed with HTTP `403 Forbidden`, Problem Details type `urn:ietf:params:wimse:error:grant-replayed`, `outcome_class: "policy"`, and `reason_code: "grant_replayed"`.
2. **Post-Dispatch Lost-Response Uncertainty (`NEG-10b`)** -- When a worker's response is lost or dropped after invoking the downstream provider (or before the gate records the outcome), subsequent presentations MUST NOT re-execute the side effect:
   - Retries presenting the original `request_id` / `operation_id` MUST receive HTTP `409 Conflict` (or HTTP `503 Service Unavailable` with a `Retry-After` header) and Problem Details type `urn:ietf:params:wimse:error:operation-in-flight`.
   - Retries for the same single-use action under a new or alternative `request_id` MUST receive HTTP `409 Conflict` (or HTTP `503 Service Unavailable` with a `Retry-After` header) and Problem Details type `urn:ietf:params:wimse:error:action-in-flight`.
   - Once the downstream provider confirms acceptance/execution during reconciliation, the gate MUST transition the action to `COMMITTED` so subsequent recovery checks observe the settled outcome without duplicating the side effect (`POS-03`).
3. **Pre-Dispatch Uncertainty and Provider Reconciliation (`NEG-10c`)** -- When a worker halts or fails prior to or during dispatch, the gate MUST reconcile state with the downstream provider according to three deterministic rules:
   - If the provider confirms acceptance or execution, the gate MUST transition the action to `COMMITTED` and subsequent recovery checks observe the settled outcome without duplicating the action.
   - If the worker stopped prior to invoking the provider and the provider authoritatively confirms non-execution, the gate MUST transition the action to `ABORTED` and MUST require fresh approval and a new grant rather than allowing re-use of the spent single-use grant without re-authorization (returning HTTP `403 Forbidden`).
   - If the provider cannot confirm whether execution occurred, the action state MUST remain open and unresolved (`IN_FLIGHT` / `AMBIGUOUS`), returning HTTP `409 Conflict` or HTTP `503 Service Unavailable` with a `Retry-After` header rather than guessing or prematurely aborting.

## Revocation Status Freshness Tiers {#sec-revocation}

Caching OAuth Token Status Lists ({{I-D.ietf-oauth-status-list}}) allows multi-hop agent workflows to verify grants without incurring an identity-provider round trip on every tool call, but introduces a freshness window during which a revoked parent grant could still validate locally. To align security posture across heterogeneous gateways, verifiers MUST enforce explicit freshness and chain-revocation rules:

1. **Full-Chain Confirmed Revocation (`NEG-11`)** -- Status evaluation MUST cover every revocable token in the chain (`DT_0` through `DT_n`), not solely the leaf token `DT_n`. When a current, authoritative status assertion (including after a successful refresh of an expired cache entry) establishes revocation of **any** token in the presented chain (root, intermediate, or leaf), the gate MUST deny the request with HTTP `401 Unauthorized`, include a `WWW-Authenticate: DPoP error="invalid_token"` challenge header ({{RFC9449}}), record `outcome_class: "policy"` and `reason_code: "revoked"`, and MUST NOT disclose which hop in the chain was revoked.
2. **Inclusive Cache-Age Measurement and Unreachable Status (`max_status_age`, `POS-04`, `NEG-12`)** -- Cache age MUST be measured in seconds at the revocation check from completion of the last successful resolution of the applicable status artifact (a cache read or failed refresh MUST NOT reset that origin). A cached status assertion meets `max_status_age` only when its age is in the inclusive interval `[0, max_status_age]` (for example, when `max_status_age = 300`, ages `299` and `300` seconds are eligible, whereas `301` seconds is stale). If cached status metadata exceeds `max_status_age` and refresh succeeds with stale data, record `outcome_class: "availability"` and `reason_code: "revocation_stale"` (HTTP `503`). If the revocation status endpoint is unreachable or times out, record `outcome_class: "availability"` and `reason_code: "revocation_unreachable"` (HTTP `503`, while preserving `Retry-After` guidance where applicable).
3. **Risk-Tiered Verification Modes** -- Local gate policy SHOULD classify protected tool operations into at least two tiers:
   - **Standard / Read-Scoped Operations** -- MAY rely on cached status lists within inclusive `max_status_age`.
   - **High-Impact / Mutating Operations** -- MUST perform a synchronous status check prior to execution, or MUST require short-lived, single-use leaf grants whose total validity window (`exp - iat`) does not exceed `max_status_age` and whose `jti` lifecycle follows {{sec-single-use}}.

# Transport Binding Across MCP and A2A Boundaries {#sec-bindings}

This version of the profile defines bindings exclusively for **HTTP-based transports** so that {{RFC9449}} DPoP proofs (which require an HTTP method and target URI) and {{sec-wire-errors}} HTTP error semantics apply uniformly. Non-HTTP transports -- specifically MCP `stdio` and A2A gRPC -- are out of scope for this profile and require a separate non-HTTP proof-of-possession binding.

## Model Context Protocol (MCP Revision `2026-07-28`, Streamable HTTP) {#sec-mcp}

Because the baseline {{MCP}} authorization specification defaults to `Authorization: Bearer`, this profile extends MCP Streamable HTTP for DPoP-aware clients using {{RFC9728}} Protected Resource Metadata:

- **Authorization Server and Resource Server Metadata** -- Consistent with {{RFC9449}}, the issuing Delegation Authority (Authorization Server) MUST publish `dpop_signing_alg_values_supported` in its OAuth Authorization Server Metadata and MUST include `ES256` in that list. At the resource-server boundary, the MCP server or Pre-Execution Policy Gate MUST publish RFC 9728 Protected Resource Metadata ({{RFC9728}}) advertising `dpop_signing_alg_values_supported` (including `ES256`) and `dpop_bound_access_tokens_required`, MUST accept `ES256` for DPoP proof verification, and MUST return HTTP `401 Unauthorized` with a `WWW-Authenticate: DPoP ...` challenge header ({{RFC9449}}) including `resource_metadata` and `algs` (including `ES256`) when rejecting an unauthenticated or Bearer-only request.
- **Client Algorithm Choice** -- DPoP-aware MCP clients implementing this profile MUST support `ES256` and MUST use `ES256` by default when requesting a DPoP-bound delegation token prior to obtaining the Resource Server's `algs` list. Once the Resource Server's `WWW-Authenticate: DPoP algs="..."` list is known, the client MUST verify that `ES256` is present in that list and compute the intersection with the Authorization Server's `dpop_signing_alg_values_supported` metadata. If `ES256` is omitted from the Resource Server's `algs` list (even if another mutually supported algorithm appears in both lists) or the intersection is empty, the client MUST treat the configuration as non-conforming, fail closed, MUST NOT obtain a token, and -- if a default `ES256` token was already obtained -- MUST NOT present that token and MUST discard it. Otherwise, the client MUST select a signing algorithm from that intersection. Ordinary Bearer-only MCP OAuth clients are not expected to interoperate with this profile extension and will fail closed at the gate.
- **Token and Key Continuity** -- Consistent with {{RFC9449}}, a DPoP-bound delegation token is bound to a specific public key (represented by its JWK thumbprint in `cnf.jkt`), not to a signing algorithm. Once `DT_n` is issued, the client MUST continue to use the public key whose JWK thumbprint matches `DT_n.cnf.jkt` for all DPoP proofs presented with that token. If a client already obtained an `ES256` token before seeing the Resource Server's `algs` list, it continues using that bound key; if switching algorithms requires changing to a different key, the client MUST obtain a new delegation token bound to the new key before presenting it to the gate.
- **Request Carriage** -- DPoP-aware clients invoking an MCP server over Streamable HTTP through a Pre-Execution Policy Gate MUST carry:
  - The leaf token and DPoP proof in the HTTP `Authorization: DPoP <DT_n>` and `DPoP: <proof>` headers ({{RFC9449}}).
  - The ordered ancestor chain (`DT_0` through `DT_{n-1}`) in the `WIMSE-Delegation-Chain` HTTP header (comma-separated compact JWS values).
  - When paired audit records ({{sec-audit}}) are being emitted, clients and gates MUST propagate `WIMSE-Chain-Id` and `WIMSE-Invocation-Id` HTTP headers across hops.

### Streamable HTTP DPoP and Single-Use `jti` Handling (`GET` SSE Reconnects vs. `POST`) {#sec-mcp-sse}

Under MCP Streamable HTTP (revision `2026-07-28`), clients open long-lived `GET` Server-Sent Events (SSE) streams (potentially reconnecting with `Last-Event-ID`) separately from `POST` requests carrying tool invocations. Implementations MUST separate transport-level DPoP proof replay tracking from single-use delegation grant redemption:

- **Fresh DPoP Proofs on Reconnect** -- Every `GET` SSE reconnect carrying `Last-Event-ID` MUST present a newly minted DPoP proof with a fresh `jti`, `iat`, `htm` (`GET`), and `htu` matching the SSE endpoint. Resource servers MUST enforce DPoP proof replay protection per HTTP request proof `jti` rather than rejecting reconnects that resume an existing stream.
- **Isolation from Single-Use Grant `jti`** -- A `GET` SSE reconnect with `Last-Event-ID` is a transport stream resumption, not a new execution of a downstream side effect. It MUST NOT consume, redeem, or trigger a false `jti_replay` (`401`) error against the single-use delegation grant `DT_n.jti` bound to an `IN_FLIGHT` or `COMMITTED` `POST` tool invocation.
- **Fail-Closed Validation on `POST` Invocations** -- Single-use grant redemption and the atomic `IN_FLIGHT` / `COMMITTED` / `ABORTED` lifecycle defined in {{sec-single-use}} apply strictly to side-effecting `POST` operations. Replaying an already-redeemed `DT_n.jti` on a new `POST` request MUST continue to fail closed per `NEG-10a` / `NEG-10b`.

## Agent-to-Agent Protocol (A2A v1.0.0, HTTP/JSON-RPC) {#sec-a2a}

When an orchestrator delegates an A2A task over HTTP ({{A2A}}):

- **Agent Card Authentication and Extension Advertisement** -- A2A servers supporting this profile MUST declare the HTTP `DPoP` authentication scheme in their Agent Card's `securitySchemes` (e.g., `type: "http"`, `scheme: "DPoP"`) and bind it in `securityRequirements`. Servers MUST also advertise the extension URI `urn:ietf:params:wimse:a2a:delegation:v1` under `capabilities.extensions`.
- **Protocol Version and Extension Opt-In** -- Clients MUST include the `A2A-Version: 1.0` HTTP header on all requests. Clients exercising delegated authority MUST opt into the extension by including `urn:ietf:params:wimse:a2a:delegation:v1` in both the `A2A-Extensions` HTTP request header and the `Message.extensions` array.
- **Message Carriage (`SendMessage` / `SendStreamingMessage`)** -- The caller MUST carry the DPoP proof and leaf token in the HTTP `Authorization: DPoP <DT_n>` and `DPoP: <proof>` headers and pass the attenuated child chain (`DT_0 ... DT_i`), `chain_id`, and `invocation_id` inside the `Message.metadata` object under the key `"urn:ietf:params:wimse:a2a:delegation:v1"`.
- **No Credential Collapse** -- Receiving A2A agents MUST NOT replace the inbound chain with a static service-account credential when invoking downstream tools; they MUST treat the inbound chain as the strict upper bound for any subsequent tool calls or sub-delegations.

# Execution Provenance and Audit Correlation (PROVISIONAL) {#sec-audit}

*Editor's Note -- This section is provisional pending two open alignments: (1) reconciling the sidecar correlation-ID and Merkle-rooted receipt profile (`nti.wimse.interop/1`, PR #2 merged / PR #5 `c1fea58`) discussed with Abisheak P on the WIMSE mailing list, and (2) documenting the formal field-mapping delta against {{I-D.gilda-audit-agent-audit-record}} (draft-04). Specifically, {{I-D.gilda-audit-agent-audit-record}} defines a single combined audit record carrying a producer-chosen `correlation.id`, request digest, decision, and effect together, whereas this profile proposes paired append-only events (`gate_decision` + `execution_outcome`) to preserve forensic integrity when downstream tools crash or time out. External pre-interaction freshness windows and principal-binding retry semantics are tracked alongside {{I-D.tanase-ain-authoritative-resolution}} and {{I-D.bu-agentproto-security-principal-binding}}. The formula, canonicalization, and event shapes below should not be treated as settled until those alignments are recorded.*

A valid delegation chain proves only that authority was granted under stated constraints; it does not prove that a Pre-Execution Policy Gate permitted a specific invocation or what effect occurred downstream.

## Chain Identifier Versus Invocation Identifier {#sec-ids}

Because a single delegation chain (`DT_0 ... DT_n`) may be legitimately exercised across multiple tool invocations within its validity window, provenance records MUST distinguish between the **chain lineage** and the **individual invocation**:

1. **Chain Identifier (`chain_id`)** -- A deterministic, fixed-size (43-character base64url) digest uniquely committing to the root issuer and the exact leaf grant without exposing raw PII or sensitive claims. Inputs MUST be length-framed using a 4-byte unsigned big-endian integer (`uint32be`) representing the exact **UTF-8 octet length** of each field:

   ~~~
   leaf_digest = SHA-256(JWS_Signing_Input(DT_n))
   chain_id    = base64url(SHA-256(
                   uint32be(octets(DT_0.iss)) || UTF8(DT_0.iss) ||
                   uint32be(octets(DT_n.iss)) || UTF8(DT_n.iss) ||
                   uint32be(32)               || leaf_digest
                 ))
   ~~~

Where `octets(s)` is the byte length of the UTF-8 encoding of string `s`. Because `DT_n` commits cryptographically to `DT_{n-1}` via `par_hash` (and transitively to `DT_0`), committing to `leaf_digest` alongside `DT_0.iss` and `DT_n.iss` uniquely identifies the entire chain and leaf grant even when child issuers differ. To limit cross-chain correlation across intermediate policy gates, A2A hops, and receiving runtimes, the root delegation token's subject (`DT_0.sub`) MAY use a chain-scoped reference resolvable only by the `DT_0` issuer (see {{I-D.molas-agent-principal-refs}}). Any such reference MUST still satisfy tenant or domain scoping configured for the issuer under {{sec-tda-config}}, preserve byte-for-byte `sub` equality across all derived tokens in the chain (`DT_i.sub == DT_0.sub`) under {{sec-monotonic}}, and enforce redelegation restrictions under `NEG-04`.

2. **Invocation Identifier (`invocation_id`)** -- A unique per-request identifier (e.g., UUIDv7) generated at `T=0` by the Pre-Execution Policy Gate. Pairing `chain_id` with `invocation_id` ensures that repeated calls under the same grant share a common `chain_id` while each `gate_decision` pairs unambiguously 1-to-1 with its corresponding `execution_outcome`.

## Paired Audit Records, Envelope, and Tamper-Evidence {#sec-audit-records}

Implementations exporting execution provenance SHOULD emit two immutable JSON records serialized using JSON Canonicalization Scheme ({{RFC8785}}) and signed as compact JWS envelopes by the gate's audit-signing key:

- **Audit-Signing Key Trust and Algorithms** -- Gate audit-signing keys MUST be distributed out-of-band to auditors via pinned JWKS or a dedicated audit trust store (distinct from TDA and Workload Identity stores). Conformant gates and independent audit verifiers MUST support `ES256` as a mandatory-to-implement (MTI) signing and verification algorithm to ensure baseline cross-implementation interoperability, and MAY additionally support `EdDSA`.
- **Hash Chaining and Chain-Head Anchoring** -- JWS signing provides per-record authenticity and integrity, but does not by itself prevent record deletion or tail truncation. Deployments requiring append-only tamper-evidence MUST include a `prev_record_hash` field in each record equal to the base64url-encoded SHA-256 digest of the complete compact JWS serialization of the immediately preceding record in the gate's log stream (using a fixed 32-byte zero digest for the genesis record). Because hash chaining alone cannot detect deletion of the final records in a stream, deployments MUST also periodically anchor the current chain-head digest (together with its monotonic sequence number and UTC timestamp) to an external append-only transparency log, ledger, or independently signed checkpoint store.

The two record types are:

1. **Gate Decision Record (`event_type: "gate_decision"`)** -- Emitted synchronously at `T=0` before forwarding an allowed request or immediately upon denying or holding a request. MUST include `chain_id`, `invocation_id`, RFC 3339 UTC `timestamp`, `decision` (`"allow"`, `"deny"`, or `"hold"`), `outcome_class` (`"allow"`, `"policy"`, `"availability"`, or `"could_not_verify"`), `reason_code` (from the closed profile set in {{tab-conformance}} when `decision` is `"deny"` or `"hold"`), `chain_summary` (`root_iss`, `sub`, ordered `actor_chain`, `del_depth`, `leaf_jti`, and `leaf_par_hash` -- where `leaf_par_hash` MUST be present when `del_depth > 0` and MUST be omitted when `del_depth == 0`), `target` (`aud`, tool/operation identifier, SHA-256 digest of the canonicalized request payload), and `policy_ref`.
2. **Execution Outcome Record (`event_type: "execution_outcome"`)** -- Emitted only when `decision` was `"allow"`, upon tool completion, error, or gate-enforced timeout. MUST include `chain_id`, `invocation_id`, RFC 3339 UTC `timestamp`, `outcome_status` (`"success"`, `"error"`, `"timeout"`, or `"unknown"`), `downstream_status`, and `latency_ms`.

**Incomplete-Pair Recovery** -- If the gate crashes or restarts after emitting a `gate_decision` with `decision: "allow"` and cannot emit an `execution_outcome`, auditors MUST treat any `gate_decision` lacking a matching `execution_outcome` beyond the configured `max_execution_ttl` as an indeterminate (`"unknown"`) execution requiring forensic review.

# Conformance and Negative Test Matrix {#sec-conformance}

Implementations claiming conformance with this profile MUST pass both baseline positive flows ({{tab-positive}}) and a deterministic negative and edge-case conformance suite ({{tab-conformance}}) verifying fail-closed rejection and recovery semantics. The `reason_code` values in {{tab-conformance}} constitute a **closed, normative profile-defined set** for audit-log conformance testing (distinct from coarse-grained wire errors in {{sec-wire-errors}}).

## Positive Conformance Cases {#sec-pos-matrix}

| ID | Scenario and Expected Result | Class (HTTP) | `reason_code` |
| :--- | :--- | :--- | :--- |
| `POS-01` | **Valid Attenuated Delegation Chain:** Single-hop or multi-hop attenuated chain with matching `aud`, valid `par_hash` chain, within `del_max_depth`, and valid DPoP proof succeeds and emits correlated audit records. | `allow` (200) | `authorized` |
| `POS-02` | **Single-Use Grant Commit:** Single-use leaf grant `DT_n` with a fresh `jti` transitions `IN_FLIGHT -> COMMITTED` once and executes the target operation exactly once. | `allow` (200) | `authorized` |
| `POS-03` | **Post-Dispatch Lost-Response Reconciliation:** Worker delivers downstream call and drops its response before gate recording; subsequent recovery reconciles provider acceptance to `COMMITTED` with zero duplicate side effects and returns the settled outcome. | `allow` (200) | `reconciled_committed` |
| `POS-04` | **Inclusive Revocation Cache Boundary:** Cached revocation status evaluated at age `299s` and `300s` (for `max_status_age = 300s`) remains eligible and succeeds without triggering stale-status fail-closed rejection. | `allow` (200) | `authorized` |
{: #tab-positive title="Positive Conformance Test Matrix"}

**POS-03 companion control (reconciliation answer binding).**
Start with an unsettled action and two recorded, read-only reconciliation
calls to the same provider. Their request bodies differ only in request
identifier. Independently of the answers, retain an authenticated
reference unique to each expected call within scope. Check each signed
answer against its call record and verify that both answers carry the
same valid receipt for the original effect.

Replay the two intact request-answer pairs in the original order and
in reverse order, starting each replay from the same `IN_FLIGHT`
snapshot. Verify that both associations are supported in each replay.
The action transitions to `COMMITTED` exactly once, on the first answer.
The second answer leaves the state and outcome unchanged.

On a fresh offline copy of that snapshot, keep the requests in their
original order and exchange only the complete signed answers.
Both signatures and the effect receipt still verify.
The consumer rejects both associations because each protected reference
identifies the other call. A missing or unauthenticated reference leaves
the association unverified. Neither result supplies confirmation for
that call. Without other authoritative confirmation the action remains
unresolved and is not dispatched again. Restoring the correct answers
allows a single transition to `COMMITTED`. Check for additional dispatches
separately using evidence of execution attempts.

## Negative and Edge-Case Conformance Matrix {#sec-neg-matrix}

For every denied request in {{tab-conformance}}, the Pre-Execution Policy Gate MUST satisfy three observable assertions:

1. **Zero Downstream Invocations (Multi-Path Receiver Observation Rule)** -- The protected tool, MCP server, or downstream API receives zero requests. For zero-arrival assertions on denied requests, the test harness MUST identify the protected receiver ingress, bind every delivery attempt across **all** applicable paths (both direct and retry routes) from prior to submission through a justified delivery/retry deadline, and SHOULD verify harness visibility with a separate positive control. One matching arrival refutes zero arrivals even if another path has a gap; if no arrival is observed and path coverage cannot be established, the harness MUST report the assertion as `"unverified"` and MUST NOT award a pass.
2. **Expected HTTP Wire Response Class** -- The caller receives HTTP `401` / `403` for `policy` failures, HTTP `409` / `503` (or `403` after authoritative non-execution abort) for in-flight recovery holds, or HTTP `503` for `availability` and `could_not_verify` failures per {{sec-wire-errors}}.
3. **Audit Emission** -- A Gate Decision Record with the expected `decision`, `outcome_class`, and exact `reason_code` is emitted.

#### Recomputable Zero-Arrival Evidence (`receiver_observation`) {#sec-receiver-obs}

To make zero-arrival claims on denied or pre-admission-blocked requests auditable and recomputable rather than relying on unverified assumptions, conformance harnesses and schema records SHOULD bind a structured `receiver_observation` object per negative test run:

- `receiver_id` (or target service URI) -- Identifies the protected receiver ingress evaluated by the assertion.
- `required_paths` and `observed_paths` -- Enumerates the complete set of in-scope ingress, retry, and store-and-forward paths (`required_paths`) versus the paths actually covered by harness observation (`observed_paths`).
- `denied_at_unix` and `reason_code` -- Records the denial timestamp and normalized profile `reason_code` (without coercing unmapped external codes into a known denial reason).
- `observation_deadline_unix` -- Defines the end of the observation window through which arrivals are evaluated.
- `arrival_log_digest` -- Provides a cryptographic digest or hash-chained log reference over observed receiver arrivals (noting that log integrity alone does not prove arrival-set completeness).

Harnesses MUST evaluate `receiver_observation` into one of three distinct outcome states:

- `refuted` -- One or more attributable arrivals are observed on any in-scope path through `observation_deadline_unix`.
- `supported` -- Zero attributable arrivals are observed across all paths in `required_paths` (`observed_paths` covers all in-scope paths) through `observation_deadline_unix`.
- `unverified` -- Zero arrivals are observed on the covered paths, but path coverage is incomplete (one or more required paths were omitted or unobserved before `observation_deadline_unix`, or required timing/log-completeness evidence is absent). Partial path coverage MUST NOT be reported as `supported`.

| ID | Scenario and Adversarial or Operational Condition | Class (HTTP) | `reason_code` |
| :--- | :--- | :--- | :--- |
| `NEG-01` | **Non-Monotonic Scope Escalation:** Hop 1 presents a validly signed `DT_1` widening `resource` (`org/project-alpha/docs` to `org/project-alpha/secrets`) or `action` (`repo:read` to `repo:write`) relative to `DT_0`. | `policy` (403) | `scope_escalation` |
| `NEG-02` | **Broken `par_hash` Lineage:** Leaf token `DT_n` is presented alongside a modified or missing `DT_{n-1}` whose JWS Signing Input SHA-256 does not match `DT_n.par_hash`. | `policy` (403) | `par_hash_mismatch` |
| `NEG-03` | **Re-Delegation Depth Violation:** Hop 1 delegates `DT_2` (`n = 2`) when `DT_0.del_max_depth` or the TDA depth ceiling is `2` (violating `n < effective_max_depth`), or when `DT_1.del_max_depth > DT_0.del_max_depth`. | `policy` (403) | `depth_exceeded` |
| `NEG-04` | **Prohibited Redelegation (`allow_redelegation: false`):** A parent token `DT_{i-1}` sets `allow_redelegation: false`, yet a derived child token `DT_i` is presented. | `policy` (403) | `redelegation_forbidden` |
| `NEG-05` | **Audience Mismatch (`aud`):** Valid, unrevoked delegation chain bound to Tool A's `aud` is replayed against Tool B's Pre-Execution Policy Gate. | `policy` (403) | `aud_mismatch` |
| `NEG-06` | **Missing or Mismatched `cnf` Proof / DPoP Invalid:** Valid delegation chain is presented without a matching DPoP ({{RFC9449}}) holder proof bound to `DT_n.cnf`, or with mismatched `htm` / `htu` / DPoP `jti` replay. | `policy` (401) | `cnf_invalid` |
| `NEG-07` | **DPoP `ath` Hash Mismatch:** Valid DPoP proof bound to `DT_n.cnf` carries an `ath` claim that does not match the base64url SHA-256 digest of `DT_n`. | `policy` (401) | `dpop_ath_mismatch` |
| `NEG-08` | **Untrusted Issuer or Invalid Signature:** Any token `DT_i` is signed by an untrusted issuer, a Workload Identity key rather than a registered TDA key, an unapproved `alg`, or fails signature verification. | `policy` (401) | `untrusted_issuer` |
| `NEG-08a` | **Synchronous Status `503` Then Fresh DPoP Proof `P2` Retry:** Gate validates DPoP proof `P1` (recording `P1.jti` in the DPoP replay cache), encounters a synchronous status-check outage returning HTTP `503` with zero downstream calls and `leaf.jti` remaining `UNSEEN` (replaying `P1` fails with `401`). Retrying before `exp` with a fresh DPoP proof `P2` passes recovered status and transitions `leaf.jti` (`UNSEEN -> IN_FLIGHT -> COMMITTED`) with at most one downstream call (`200`). | `availability` (503) then `allow` (200) | `revocation_stale` then `authorized` |
| `NEG-09` | **Expired or Premature Grant (`exp` / `nbf`):** Any token `DT_i` is evaluated outside its `[nbf, exp)` validity window beyond configured clock-skew tolerance, or violates `DT_i.exp <= DT_{i-1}.exp`. | `policy` (401) | `token_expired` |
| `NEG-10a` | **Confirmed Single-Use `jti` Replay:** A single-use leaf grant `DT_n` whose `jti` is already `COMMITTED` is replayed outside an authorized recovery context (`urn:ietf:params:wimse:error:grant-replayed`). | `policy` (403) | `grant_replayed` |
| `NEG-10b` | **Post-Dispatch Lost-Response Retry:** Worker 1 invokes the downstream provider and drops its response before recording; Worker 2 retries with the original `request_id` (`operation-in-flight`) and then a new `request_id` (`action-in-flight`) while the outcome is unknown, yielding zero duplicate executions. | `policy` (409 / 503) | `operation_in_flight` / `action_in_flight` |
| `NEG-10c` | **Pre-Dispatch Worker Halt Reconciliation:** Worker 1 halts prior to calling the downstream provider; recovering Worker 2 sees initial uncertainty, transitions to `ABORTED` requiring fresh approval (HTTP `403`) if the provider confirms non-execution, or leaves the state open (HTTP `409` / `503`) if unconfirmed. | `policy` (409 / 403) | `pre_dispatch_aborted` / `action_in_flight` |
| `NEG-11` | **Confirmed Chain Revocation:** Authoritative status assertion (including after refreshing an expired cache entry) establishes revocation of root, intermediate, or leaf token; denied with DPoP `invalid_token` challenge without disclosing which hop was revoked. | `policy` (401) | `revoked` |
| `NEG-12` | **Stale or Unreachable Revocation Status:** Cached status list age measured from last successful resolution exceeds inclusive `max_status_age` (e.g., `301s` vs. `300s` limit) or the status endpoint is unreachable/times out. | `availability` (503) | `revocation_stale` / `revocation_unreachable` |
| `NEG-13` | **Unenforceable Aggregate Constraint:** An offline or stateless gate receives a chain carrying an aggregate limit (such as `max_subtree`) that it cannot enforce without shared accounting (`urn:ietf:params:wimse:error:unenforceable-constraint`). | `could_not_verify` (503) | `unenforceable_constraint` |
{: #tab-conformance title="Mandatory Negative and Edge-Case Conformance Test Matrix"}

*Note on `NEG-08a` Retry Semantics* -- The `503` pre-admission failure followed by retry with a fresh DPoP proof `P2` aligns with the principal-binding retry and replay-cache separation behavior in Section 8.1.3 of `draft-bu-agentproto-security-principal-binding-09`. Test traces for `NEG-08a` SHOULD assert that replaying `P1` does not advance status-lookup or execution counters while a valid `P2` retry prior to `exp` completes with at most a single downstream dispatch.

# Security Considerations {#sec-security}

## Confused-Deputy and Privilege-Escalation Mitigation {#sec-sec-deputy}

Combining strict TDA trust-anchor separation, per-hop signature and algorithm verification, monotonic attenuation across `par_hash`, DPoP `cnf` proof-of-possession, and strict leaf `aud` binding prevents a compromised worker agent from replaying grants across endpoints or minting wider privileges even if it possesses valid workload identity credentials.

## Single-Use State Hygiene and Clock Skew {#sec-sec-replay}

Short-lived delegation grants paired with DPoP proofs ({{RFC9449}}) limit token replay windows. Separating confirmed replay (`NEG-10a`, `grant-replayed`) from post-dispatch in-flight retries (`NEG-10b`, `operation-in-flight` / `action-in-flight`) and pre-dispatch halt reconciliation (`NEG-10c`) prevents both duplicate side effects and premature retry collisions during network or worker response loss.

Implementations MUST ensure state transitions between `IN_FLIGHT`, `COMMITTED`, and `ABORTED` are atomic across the gate tier and bound to authenticated grant and `DT_n.cnf` holder context so unauthenticated probing cannot enumerate grant execution states. For single-use grants, state retention MUST span at least the remaining validity period of accepted leaf grants (`exp - now`) plus configured clock-skew tolerance (RECOMMENDED maximum of 30 seconds).

## Offline Verification Limits on Subtree Accounting {#sec-sec-offline}

As noted in {{I-D.asor-wimse-agent-delegation-chain}}, constraints such as `max_subtree` aggregate consumption across sibling tokens cannot be enforced solely via stateless offline inspection. Gates operating offline MUST fail closed with `outcome_class: "could_not_verify"` (`NEG-13`) when encountering aggregate constraints they cannot statefully enforce, preventing silent bypass of spending or rate ceilings while preserving clear audit distinction between policy violations and unverified constraints.

## Revocation Oracle Resistance and Audit Privacy {#sec-sec-audit}

When denying a request due to confirmed revocation (`NEG-11`), gates MUST NOT disclose which hop (`DT_0 ... DT_n`) triggered the denial, preventing adversaries from probing the revocation state of upstream parent grants.

Because `chain_id` is derived via a one-way SHA-256 hash over length-framed non-PII protocol metadata (`DT_0.iss`, `DT_n.iss`, and `leaf_digest`), it can safely traverse shared telemetry pipelines and HTTP headers. However, the paired Gate Decision Records contain `sub` and target resource identifiers and MUST be protected with appropriate access controls and integrity mechanisms (JWS signing over JCS-canonicalized payloads, paired with `prev_record_hash` chaining and periodic external chain-head anchoring to detect tail truncation).

# IANA Considerations {#sec-iana}

This document makes no request of IANA. If {{I-D.gilda-audit-agent-audit-record}} or a successor WIMSE specification establishes an IANA registry for audit denial reason codes, the `reason_code` values in {{tab-conformance}} are intended for registration within that registry.

--- back

# Changes from -00 to -01 {#app-changes}

- Added Mikhail Sergeev as co-author and expanded the conformance matrix to cover positive cases (`POS-01` through `POS-04`) and negative/edge cases (`NEG-01` through `NEG-13`).
- Refined single-use grant lifecycle semantics ({{sec-single-use}}) by decoupling grant redemption from side-effect tracking and separating confirmed replay (`NEG-10a`, HTTP `403`, `grant-replayed`), post-dispatch lost-response retries (`NEG-10b`, HTTP `409`/`503`, `operation-in-flight` / `action-in-flight`), and pre-dispatch worker halt reconciliation (`NEG-10c`), incorporating recovery patterns from {{EMILIA}}.
- Added fail-closed handling for unenforceable aggregate constraints (`NEG-13`, HTTP `503`, `outcome_class: "could_not_verify"`, `reason_code: "unenforceable_constraint"`).
- Clarified confirmed revocation across all delegation hops (root, intermediate, or refreshed leaf) returning HTTP 401 with DPoP invalid_token challenges without hop disclosure (NEG-11), defined inclusive cache-age measurement [0, max_status_age] (299s/300s eligible vs. 301s stale, POS-04 and NEG-12), and established the multi-path receiver zero-arrival observation rule ({{sec-neg-matrix}}).
- Added support in {{sec-ids}} for chain-scoped, issuer-resolvable DT_0.sub principal references ({{I-D.molas-agent-principal-refs}}) while preserving {{sec-tda-config}} constraints, DT_i.sub == DT_0.sub invariance under {{sec-monotonic}}, and NEG-04 redelegation enforcement, and updated {{sec-mcp}} to MCP revision 2026-07-28 with {{RFC9728}} Protected Resource Metadata (dpop_signing_alg_values_supported, dpop_bound_access_tokens_required, and resource_metadata on 401 DPoP challenges).
- Added reservation preconditions for `ABORTED` transitions in {{sec-single-use}}, `WIMSE-Delegation-Chain` header size budget, compact reference fallback, and HTTP `431` fail-closed handling in {{sec-header-budget}}, and MCP Streamable HTTP `GET` SSE `Last-Event-ID` reconnect isolation from single-use grant `jti` redemption in {{sec-mcp-sse}}.
- Added the `receiver_observation` evidence fields and `refuted` / `supported` / `unverified` outcome rules ({{sec-receiver-obs}}) and the synchronous status `503` to fresh DPoP proof `P2` retry conformance case (`NEG-08a`) in {{sec-neg-matrix}}.
- Added digest-equality verification on compact chain references in {{sec-header-budget}} and split unreachable revocation status endpoints (`revocation_unreachable`) from stale status metadata (`revocation_stale`) in {{sec-revocation}} and `NEG-12`.
- Added informative references for `I-D.tanase-ain-authoritative-resolution` and `I-D.bu-agentproto-security-principal-binding`, updated {{sec-audit}} with the `nti.wimse.interop/1` alignment note, and flagged Mikhail Sergeev's affiliation/URI for confirmation prior to final Datatracker upload.

# Implementation Status {#app-impl}

This section records the status of known implementations of the protocol defined in this specification, in accordance with RFC 7942.

- **Citadel Protocol Reference Verifier (`webMethodMan/citadel-protocol`)** -- Rust (`no_std` core validation + `tokio` pre-execution gateway) implementing full-chain signature and `par_hash` verification, typed monotonic attenuation, DPoP cryptographic binding, three-state single-use `jti` lifecycle management, and paired JCS-canonicalized audit emission.
- **EMILIA Protocol Reference Engine** -- Reference implementation demonstrating two-tier operation/action idempotency tracking, post-dispatch lost-response recovery, and authoritative pre-dispatch non-execution provider reconciliation.
- **WEXP Interoperability Harness (`WEXP-dev/wexp-interop`)** -- Independent Python/Node verification suite implementing negative conformance matrix controls, inclusive revocation cache-age boundary testing, and multi-path receiver zero-arrival observation checks.

# Acknowledgements {#app-ack}

The authors wish to thank Iman Schrock for contributing the lost-response retry ambiguity (`operation-in-flight` vs. `action-in-flight`) and pre-dispatch worker halt reconciliation cases from the EMILIA Protocol; J S He for identifying unenforceable aggregate constraints (`NEG-13`) and the `"could_not_verify"` audit outcome class; Dick Brooks for operational feedback on industrial edge gateways and transport-independent message modeling; and Abisheak P for discussions on sidecar audit correlation identifiers.
