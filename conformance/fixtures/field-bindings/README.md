# `field_bindings` KAT fixture set (proposal for `-04`)

**Status: proposal / non-normative for `-03`.** `draft-ezell-wimse-delegation-interop-profile-03`
(§3.2.1 note) keeps declarative `field_bindings` extraction semantics — closed argument
surface, whitespace-only handling, and prototype-traversal rejection — out of scope and
tracks them for `-04`. This directory is a self-contained Known-Answer-Test (KAT) set for
that work.

The point of a KAT here is that two implementations can both "fail closed" for *different*
reasons, or one can allow what the other denies, unless the extraction rules and their
precedence are pinned. Every case below fixes a single expected `decision`, a single primary
`reason_code`, and — when the decision is `ALLOW` — the exact extracted values.

License: BSD-3-Clause (same as the rest of `conformance/`). All data is synthetic.

## Files

| File | Purpose |
| :--- | :--- |
| `field-bindings-kat.json` | The KAT cases: `manifest`, `arguments`, `expected` (31 cases). |
| `field-bindings-kat.schema.json` | JSON Schema (2020-12) for the KAT file format. |
| `verify_field_bindings_kat.py` | Independent verifier and reference evaluator, Python standard library only. |

The directory is **not** wired into `-03` CI: `conformance/scripts/validate_fixtures.py`
and the `validate-fixtures.yml` workflow scan only `conformance/fixtures/positive/` and
`conformance/fixtures/negative/`, and `scripts/build_vectors.py` skips JSON files without a
top-level `id`. Adding this directory leaves both untouched.

## Model

A case combines:

* `manifest.field_bindings` — an **ordered** list of bindings `{constraint_key, pointer}`,
  where `pointer` is an RFC 6901 JSON Pointer into the request's `arguments` document
  (same vocabulary as the §3.2.1 example: `path_prefix`, `max_amount`,
  `allowed_resources`);
* `arguments` — any JSON value (normally an object) addressed by those pointers;
* `expected` — `decision` (`ALLOW`/`DENY`), primary `reason_code`, optional
  `secondary_reason_codes` (what else would have fired), and `extracted` (the
  `constraint_key -> value` map, **required on ALLOW**).

`ALLOW` means the bindings extracted cleanly; the extracted values are then evaluated by
the existing §3.2.1 constraint checks. `DENY` means the extraction failed closed with
exactly one primary `reason_code`. This KAT does not re-test constraint evaluation.

## Proposed reason codes (for `-04`)

| `reason_code` | Fires when |
| :--- | :--- |
| `authorized` | All pointers valid; surface closed; every bound value present, non-null, non-whitespace. |
| `invalid_pointer` | A manifest pointer is syntactically invalid RFC 6901 (`~2`, trailing `~`, non-empty without a leading `/`), or an array-index token is not a valid index (`-`, leading zero, non-numeric). |
| `path_traversal_rejected` | A **decoded** token of any manifest pointer or any argument leaf path is exactly `__proto__`, `constructor`, or `prototype`. |
| `closed_surface_violation` | Some argument leaf is not covered by a declared pointer. |
| `missing_bound_value` | A declared binding resolves to no value (absent key, out-of-range index, or a scalar where an object/array is needed), or resolves to `null`. |
| `whitespace_only_missing` | A bound value is a string whose Unicode-whitespace-stripped form is empty (includes the empty string). |

`authorized` already exists in `conformance/schema/fixture.schema.json`. The five
field-binding codes are proposed additions for the `-04` schema revision.

## Deterministic evaluation order (first match wins)

1. **Pointer syntax** — decode every manifest pointer per RFC 6901; a syntax error is
   `invalid_pointer`.
2. **Pointer shape** — walk each pointer structurally; an array-index token that is not
   `0` or `[1-9][0-9]*` (i.e. `-`, leading zero, non-numeric) → `invalid_pointer`.
3. **Traversal** — any decoded token in a manifest pointer, or in an argument leaf path,
   equal to `__proto__`, `constructor`, or `prototype` → `path_traversal_rejected`.
4. **Closed surface** — every scalar leaf of `arguments` must lie at or below a declared
   pointer (leaf path equals the pointer path, or the pointer path is a proper prefix of
   the leaf path); otherwise → `closed_surface_violation`.
5. **Bound values** — pass A, in manifest order: a binding that resolves to no value or to
   `null` → `missing_bound_value`; pass B, in manifest order: a bound value that is a
   whitespace-only (or empty) string → `whitespace_only_missing`.
6. Otherwise → `ALLOW` with `authorized` and the extracted `constraint_key -> value` map.

Each phase completes before the next one starts, and the `precedence` array in the KAT
file lists those phases in order.

## Rulings this KAT fixes

* **Escapes.** Decode once: `~1` → `/` and `~0` → `~` (RFC 6901 order). `~01` decodes to the
  literal key `~1`, **not** `/` (`FB-KAT-05`). Any other `~x` or a trailing `~` is invalid;
  a non-empty pointer that does not start with `/` is invalid.
* **`""` and `"/"`.** `""` is the whole `arguments` document; `"/"` is the member with the
  empty key `""` (`FB-KAT-06`, `FB-KAT-07`).
* **Array indices.** `0` or `[1-9][0-9]*`; leading zeros, `-`, and non-numeric tokens are
  `invalid_pointer`; a well-formed index that is out of range means the value is absent
  (`missing_bound_value`, `FB-KAT-15`). A binding to `/items/0/amount` covers **that index
  only** — sibling elements are undeclared leaves (`FB-KAT-21`).
* **Traversal tokens.** Exact, case-sensitive match on `__proto__`, `constructor`,
  `prototype` after RFC 6901 decoding, in manifest pointers and in argument leaf paths
  alike. Fail-closed regardless of the runtime language.
* **Closed surface.** Every scalar leaf of `arguments` — string, number, boolean, and
  `null` — must be covered. `null` is a present leaf, so an undeclared `null` is a
  `closed_surface_violation` (`FB-KAT-22`). Containers are not leaves; empty containers
  supply no leaves. A leaf that ends above a declared pointer (e.g. `/destination` is a
  scalar while only `/destination/path` is declared) is undeclared (`FB-KAT-23`).
* **Whitespace-only.** A bound string whose `strip()`/`trim()` is empty — spaces, tabs,
  newlines, `U+3000`, or the empty string — is missing (`whitespace_only_missing`).
  A string with non-whitespace content is a value and is **not trimmed**; the extracted
  value is byte-for-byte the input string (`FB-KAT-02`).
* **`null` vs absent.** A declared binding whose value is `null` is `missing_bound_value`
  — the same outcome as an absent key; `null` cannot satisfy a required binding
  (`FB-KAT-27`, `FB-KAT-28`). Numeric `0` is a present value, not missing (`FB-KAT-03`).
* **Precedence.** `invalid_pointer` → `path_traversal_rejected` →
  `closed_surface_violation` → `missing_bound_value` → `whitespace_only_missing`, each
  phase fully before the next (within a phase, manifest order). Collisions are pinned by
  the `precedence` cases (`FB-KAT-29`–`FB-KAT-31`).

## Run

```sh
python3 conformance/fixtures/field-bindings/verify_field_bindings_kat.py
python3 conformance/fixtures/field-bindings/verify_field_bindings_kat.py --self-test
```

The verifier uses only the Python standard library. It validates the KAT file structure,
runs the reference extraction algorithm above over every case, and compares
`decision` / `reason_code` / `extracted` against the expected answer. Exit code `0` means
all cases pass.

## Coverage

| Group | Cases | What it pins |
| :--- | :--- | :--- |
| `baseline` | 3 | valid extraction; padded non-whitespace string kept verbatim; numeric `0` is a value |
| `rfc6901_escape` | 2 | `~1`/`~0` decode order; `~01` → literal `~1` |
| `rfc6901_pointer` | 2 | `""` whole document; `"/"` empty-key member |
| `rfc6901_index` | 5 | index `0`; `01`, `-`, non-numeric → `invalid_pointer`; out-of-range → `missing_bound_value` |
| `rfc6901_invalid` | 3 | `~2`, trailing `~`, missing leading `/` → `invalid_pointer` |
| `traversal` | 3 | `__proto__`, `constructor`, `prototype` |
| `closed_surface` | 5 | extra leaf; undeclared sibling; array index 1; `null` leaf; leaf above pointer |
| `whitespace_only` | 3 | spaces; Unicode whitespace mix; empty string |
| `null_vs_absent` | 2 | `null` at declared pointer; absent declared key |
| `precedence` | 3 | traversal vs closed surface; closed surface vs whitespace; closed surface vs null |

Total: **31 cases**.
