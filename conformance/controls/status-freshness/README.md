# Status freshness and ordering

This proposed control pairs a schema-valid request fixture with an event stream and signed lists. All 14 companion envelopes live here under `fixtures/`. Use the event case name and the exact path in `inputs.json`. Local IDs may differ from historical IDs inside opaque signed data. The profile schema is unchanged. Treat IDs with added suffixes as provisional and local to this profile. In particular `NEG-11s` is a suspension control. Grant and proof identifiers are opaque.

## Locating the timing examples

AGE299 (POS-04d) reproduces the 299-second POS-04 example.
AGE300 (NEG-12h) tests the adjacent 300-second boundary.
AGE301 uses NEG-12, SAME299 uses POS-04e and R01 uses NEG-12i.
Local envelope names never replace identifiers in the signed material.
The positive examples describe expected behavior. A placeholder
digest cannot establish that a receiver actually saw a request.

## Replay offline

From the repository root, use Python 3.12 with `cryptography` and `jsonschema`. The local run used versions 50.0.0 and 4.26.0 respectively.

```sh
python3 conformance/scripts/validate_fixtures.py
python3 -B conformance/controls/status-freshness/check.py
python3 -B conformance/controls/status-freshness/replay.py > run.json
python3 -B conformance/controls/status-freshness/check.py run.json
python3 -B conformance/controls/status-freshness/appendix.py > appendix.json
```

Run the first command to check the ordinary fixtures only. The second checks the inventory and expectations before replay. The fourth compares the replay with those expectations. The fifth evaluates only the two final-row variants of the 22 December ASOR working text, Appendix B.1. It removes the configured age cap in memory at the status layer. That option cannot be represented in the unchanged HTTP fixture schema, which requires an integer maximum. No HTTP verdict is graded in this run.

## Inputs and isolation

In `inputs.json`, event times are offsets from the fixed `epoch_unix`. JWT times and fixture clocks are absolute Unix seconds. `observe` is a successful prior retrieval. `discard` removes list bytes and records the trusted Status Issuer, URI and issuance time. `restart` closes a process. The parent leaves the temporary cache intact and either keeps the order record or drops only that record before starting a new process. The new worker receives no prior event stream. `enroll` represents a genuinely new verifier. A trusted source provides the original retrieval time. Its discard record is complete and empty for `[]`, unavailable for `null`. These two conditions are test inputs. Authenticating that history in production is outside this control. A `check` with no usable answer makes a single bounded attempt against a deterministic resolver stub. The endpoint is reachable but supplies no replacement. No network is used.

Run each case as an isolated history. The list registry is a vocabulary, not a cache. Only observe the objects named in that case. In particular, the alternative B values at one issuance time belong to different trials. Pooling them would create an issuer conflict. The process checkpoint in these trials represents a complete record when present. No partial, rolled-back or malicious checkpoint is modeled.

Use the signed status reference of the sole grant and the listed Status Issuer key for this grant issuer and URI. Each case has an ES256 grant, holder proof and list material signed by separate test keys. The referenced entry is index zero in a compressed two-bit list. The runner verifies the test signatures, bindings, request clock, audience, reference and selected scope. It does not implement every requirement of the underlying drafts. The issuer's authoritative revision history cannot be proven from these inputs.

The legacy `status_list` object is a summary. Its clock is the last successful resolution recorded in the trace, even when those bytes were later discarded. Evaluate each list with **its own** successful retrieval time. The flat `revoked_jtis` array does not encode suspension. The signed list and events control this trial. A fixture-only runner cannot grade it from that array. The target request is a synthetic read. There are no operational credentials or private signing keys.

## Reading the cases

| Family | What changes | What must be observed |
| --- | --- | --- |
| AGE299 / AGE300 / AGE301 | Same X issued at 80, resolved at 100, checked at 379 / 380 / 381 | Ages from resolution are 279 / 280 / 281. Only the first list is usable. SAME299 sets both origins to 80. |
| R01 / R02 / R03 | No restart, restart with full record, restart without record | With B discarded, exclude A by supersession in the first two cases and by missing history in the third. No replacement yields unknown in all three. |
| R04+ / R04− | Only the trusted resolver's complete empty record vs no record | An established first use is insufficient on its own. With the record, the test policy accepts A. |
| C02 | Only B's value differs from R01 | Expired and discarded SUSPENDED still excludes A. No current suspension can be inferred. |
| S299 / S300 | B stays held with explicit TTL 600. Only check time changes. | Current suspension maps to revoked, then status is unknown exactly at expiry. A remains displaced. |
| R00 / C03 | Positive controls for complete empty history on restart and a later valid C | A can survive a restart when nothing was discarded and that fact was kept. An authoritative later revision may restore a suspended entry. |

In R01–R03, C02 and C03, B has no TTL and no default reuse interval. It counts for ordering. The S pair supplies the TTL needed to test a live cached B. The configured age cap is 300 except in the separate Appendix run.

`expected.json` is the answer key. `replay.py` computes status from the signed inputs and events after removing the envelope's expected section. `check.py` checks results separately. `step7` is the status outcome. `diagnostic` explains this implementation's decision. `proposed_profile` projects the decision to [decision, HTTP status, outcome class, reason] under the proposed profile. Only these four profile fields are compared dynamically. An active SUSPENDED decision uses the existing revoked denial response for this request only. The absence of a usable successor is reported as status_unknown when supersession or unavailable history matters.

HTTP response headers, Problem Details, effect counts, receiver arrivals and absence of forwarding are expectations only. The trial never sends the requests. A positive Step 7 outcome alone cannot authorize the action. An availability failure supplies no evidence of zero delivery.

## Scope of the HTTP fixtures

The four age controls AGE299, AGE300, AGE301 and SAME299 use one grant with an explicit status reference and a synthetic read operation. For AGE300 and AGE301 the expected decision remains a refusal with zero invocations. The offline record has no receiver log. Keep the required paths, mark coverage incomplete and record unverified. For AGE299 and SAME299 the example deadline and the all-zero digest describe a test target only. A live test must supply its own observation window, coverage evidence and actual log digest. The offline run cannot assert receiver coverage. For successful requests check the expected arrival count separately.

The profile retains its nonnegative list-age floor when a maximum age is configured. The trials use zero clock tolerance. They exercise one status-bearing hop. A mixed chain's HTTP priority, timeouts, equal-issuance conflicts and the separate question of obtaining the same bytes again after losing history are outside this set. The static fixture validation workflow alone does not execute these controls.

## TSL claim and HTTP cache boundaries

These are input and cache checks for a JWT Status List Token.
They precede the final decision. Use an otherwise valid list and
grant, a matching URI and an in-range index. Use seconds, no local
age cap, issuance at 80, expiry at 200 and retrieval at 90 unless
overridden. For a cached copy check at 100. A cache hit never
advances the retrieval time.

| Input | Expected result for this copy |
| --- | --- |
| Freshly fetched at 100 with `ttl` equal to `0`, `-1`, `null`, `true` or `"10"` | Invalid claim even on first use. A configured interval cannot repair it. |
| Cached, no `ttl`, HTTP `max-age=600` | No reuse without a configured interval. With an interval of 11 the time check passes. |
| Cached, `ttl=9`, HTTP `max-age=600` | No reuse. The signed interval ended at 99. |
| Cached, `ttl=60`, `exp=100`, HTTP `max-age=600` | Expired despite both cache lifetimes. |
| Cached, `ttl=0.5`, check at 90.25 and 90.5 | A positive fraction is a valid JWT claim. Only the earlier check passes the profile time limits. |

See RFC 10100 Sections 5.1, 8.2 and 8.3 and profile Section 3.5.
These examples do not require an HTTP exchange. A failed check on
one copy does not decide whether a replacement is available.
