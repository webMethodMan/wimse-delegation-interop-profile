#!/usr/bin/env python3
"""Independent verifier for the field_bindings KAT fixture set.

Python standard library only (no jsonschema, no third-party packages).

Usage:
    python3 verify_field_bindings_kat.py            # lint + evaluate all KAT cases
    python3 verify_field_bindings_kat.py --self-test # RFC 6901 decoder / helper self-tests
    python3 verify_field_bindings_kat.py --kat PATH  # use another KAT file

What it does:
    1. Lints field-bindings-kat.json (structure, ids, vocabulary, coverage).
    2. Runs the reference field_bindings extraction algorithm (the deterministic
       order documented in README.md) over every case and compares the produced
       `decision`, `reason_code` and (on ALLOW) `extracted` map with `expected`.
    3. Exits 0 only when every case matches its expected answer.

Proposal for draft-ezell-wimse-delegation-interop-profile-04; non-normative
for -03. License: BSD-3-Clause (conformance/).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterator

HERE = Path(__file__).resolve().parent
DEFAULT_KAT = HERE / "field-bindings-kat.json"

TRAVERSAL_TOKENS = frozenset({"__proto__", "constructor", "prototype"})
ALLOW_CODE = "authorized"
DENY_CODES = (
    "invalid_pointer",
    "path_traversal_rejected",
    "closed_surface_violation",
    "missing_bound_value",
    "whitespace_only_missing",
)
ALL_CODES = (ALLOW_CODE,) + DENY_CODES
GROUPS = (
    "baseline",
    "rfc6901_escape",
    "rfc6901_pointer",
    "rfc6901_index",
    "rfc6901_invalid",
    "traversal",
    "closed_surface",
    "whitespace_only",
    "null_vs_absent",
    "precedence",
)
INDEX_RE = re.compile(r"^(0|[1-9][0-9]*)$")
ID_RE = re.compile(r"^FB-KAT-[0-9]{2}$")
MIN_CASES = 12


class PointerError(ValueError):
    """Raised when a manifest pointer is not valid RFC 6901 syntax."""


class _Sentinel:
    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return self.name


ABSENT = _Sentinel("ABSENT")
INVALID_INDEX = _Sentinel("INVALID_INDEX")


# ---------------------------------------------------------------------------
# RFC 6901 JSON Pointer
# ---------------------------------------------------------------------------

def decode_pointer(pointer: str) -> list[str]:
    """Decode an RFC 6901 JSON Pointer into its reference tokens.

    Raises PointerError when the pointer is not RFC 6901 syntax:
      * a non-empty pointer that does not start with "/", or
      * a "~" not followed by "0" or "1" (including a trailing "~").

    Decoding is single-pass in RFC 6901 order (~1 -> "/", ~0 -> "~"), so
    "~01" yields the literal token "~1" and never "/".
    """
    if not isinstance(pointer, str):
        raise PointerError("pointer must be a string")
    if pointer == "":
        return []
    if not pointer.startswith("/"):
        raise PointerError("non-empty pointer must start with '/'")
    tokens: list[str] = []
    for raw in pointer.split("/")[1:]:
        out: list[str] = []
        i = 0
        while i < len(raw):
            ch = raw[i]
            if ch == "~":
                if i + 1 >= len(raw):
                    raise PointerError("trailing '~' in reference token")
                nxt = raw[i + 1]
                if nxt == "0":
                    out.append("~")
                elif nxt == "1":
                    out.append("/")
                else:
                    raise PointerError("invalid escape '~%s'" % nxt)
                i += 2
            else:
                out.append(ch)
                i += 1
        tokens.append("".join(out))
    return tokens


def resolve(tokens: list[str], document: Any) -> Any:
    """Walk decoded tokens through a JSON document.

    Returns the addressed value, ABSENT when no value exists (missing key,
    out-of-range array index, or a scalar where a container is needed), or
    INVALID_INDEX when a token is applied to an array but is not a valid
    RFC 6901 array index ("0" or [1-9][0-9]*; "-", leading zeros, and
    non-numeric tokens are invalid).
    """
    current = document
    for token in tokens:
        if isinstance(current, dict):
            if token not in current:
                return ABSENT
            current = current[token]
        elif isinstance(current, list):
            if not INDEX_RE.match(token):
                return INVALID_INDEX
            index = int(token)
            if index >= len(current):
                return ABSENT
            current = current[index]
        else:
            return ABSENT
    return current


# ---------------------------------------------------------------------------
# field_bindings extraction semantics (proposal for -04)
# ---------------------------------------------------------------------------

def iter_leaf_paths(value: Any, prefix: tuple[str, ...] = ()) -> Iterator[tuple[str, ...]]:
    """Yield the token path of every scalar leaf (string, number, bool, null).

    Containers are not leaves; an empty object or array supplies no leaves.
    A scalar root document is a leaf at the empty path ().
    """
    if isinstance(value, dict):
        for key, child in value.items():
            yield from iter_leaf_paths(child, prefix + (str(key),))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from iter_leaf_paths(child, prefix + (str(index),))
    else:
        yield prefix


def is_whitespace_only(value: str) -> bool:
    """True when the string's Unicode-whitespace-stripped form is empty.

    Covers the empty string and strings made only of spaces, tabs, newlines,
    U+3000 IDEOGRAPHIC SPACE, and the rest of Unicode White_Space.
    """
    return value.strip() == ""


def is_covered(leaf: tuple[str, ...], pointer_tokens: list[str]) -> bool:
    """A leaf is covered when its path equals a declared pointer path or lies below it."""
    pointer = tuple(pointer_tokens)
    return leaf == pointer or (len(pointer) < len(leaf) and leaf[: len(pointer)] == pointer)


def evaluate(manifest: dict[str, Any], arguments: Any) -> dict[str, Any]:
    """Reference extraction with the deterministic order fixed by the KAT.

    1. pointer syntax (RFC 6901)            -> invalid_pointer
    2. pointer shape / array-index syntax  -> invalid_pointer
    3. traversal tokens (pointers + leaves)-> path_traversal_rejected
    4. closed argument surface             -> closed_surface_violation
    5. bound values, in manifest order:    -> missing_bound_value (pass A),
                                              whitespace_only_missing (pass B)
    6. otherwise                           -> ALLOW authorized (+ extracted)
    """
    bindings = manifest.get("field_bindings") or []

    # 1. Pointer syntax
    pointers: list[list[str]] = []
    for binding in bindings:
        try:
            pointers.append(decode_pointer(binding.get("pointer")))
        except PointerError:
            return {"decision": "DENY", "reason_code": "invalid_pointer"}

    # 2. Pointer shape: array-index syntax (before traversal and the surface check)
    resolved: list[Any] = []
    for tokens in pointers:
        outcome = resolve(tokens, arguments)
        if outcome is INVALID_INDEX:
            return {"decision": "DENY", "reason_code": "invalid_pointer"}
        resolved.append(outcome)

    # 3. Traversal tokens in manifest pointers and in argument leaf paths
    for tokens in pointers:
        if any(token in TRAVERSAL_TOKENS for token in tokens):
            return {"decision": "DENY", "reason_code": "path_traversal_rejected"}
    leaf_paths = list(iter_leaf_paths(arguments))
    for leaf in leaf_paths:
        if any(token in TRAVERSAL_TOKENS for token in leaf):
            return {"decision": "DENY", "reason_code": "path_traversal_rejected"}

    # 4. Closed argument surface
    for leaf in leaf_paths:
        if not any(is_covered(leaf, tokens) for tokens in pointers):
            return {"decision": "DENY", "reason_code": "closed_surface_violation"}

    # 5a. Bound values: absence or null, in manifest order
    for outcome in resolved:
        if outcome is ABSENT or outcome is None:
            return {"decision": "DENY", "reason_code": "missing_bound_value"}

    # 5b. Bound values: whitespace-only strings, in manifest order
    for outcome in resolved:
        if isinstance(outcome, str) and is_whitespace_only(outcome):
            return {"decision": "DENY", "reason_code": "whitespace_only_missing"}

    # 6. ALLOW
    extracted: dict[str, Any] = {
        binding["constraint_key"]: outcome for binding, outcome in zip(bindings, resolved)
    }
    return {"decision": "ALLOW", "reason_code": "authorized", "extracted": extracted}


# ---------------------------------------------------------------------------
# Lint and coverage
# ---------------------------------------------------------------------------

def lint(kat: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(kat, dict):
        return ["KAT file must be a JSON object"]

    for field in ("kat_version", "kat_id", "description", "license", "reason_codes", "precedence", "cases"):
        if field not in kat:
            errors.append(f"missing top-level field '{field}'")
    if kat.get("kat_version") != "0.1":
        errors.append("kat_version must be '0.1'")
    if kat.get("license") != "BSD-3-Clause":
        errors.append("license must be 'BSD-3-Clause'")
    if kat.get("reason_codes") != list(ALL_CODES):
        errors.append(f"reason_codes must be exactly {list(ALL_CODES)}")
    if kat.get("precedence") != list(DENY_CODES):
        errors.append(f"precedence must be exactly {list(DENY_CODES)}")

    cases = kat.get("cases")
    if not isinstance(cases, list):
        return errors + ["cases must be an array"]
    if len(cases) < MIN_CASES:
        errors.append(f"cases must contain at least {MIN_CASES} entries")

    seen_ids: set[str] = set()
    for index, case in enumerate(cases):
        where = f"cases[{index}]"
        if not isinstance(case, dict):
            errors.append(f"{where}: not an object")
            continue
        cid = case.get("id")
        if not isinstance(cid, str) or not ID_RE.match(cid):
            errors.append(f"{where}: id must match FB-KAT-NN")
        elif cid in seen_ids:
            errors.append(f"{where}: duplicate id {cid}")
        else:
            seen_ids.add(cid)
            where = cid
        if not isinstance(case.get("title"), str) or not case["title"].strip():
            errors.append(f"{where}: title missing")
        if case.get("group") not in GROUPS:
            errors.append(f"{where}: unknown group {case.get('group')!r}")
        if not isinstance(case.get("section_ref"), str) or not case["section_ref"]:
            errors.append(f"{where}: section_ref missing")

        manifest = case.get("manifest")
        if not isinstance(manifest, dict):
            errors.append(f"{where}: manifest missing")
        else:
            bindings = manifest.get("field_bindings")
            if not isinstance(bindings, list) or not bindings:
                errors.append(f"{where}: manifest.field_bindings must be a non-empty array")
            else:
                keys: set[str] = set()
                for b_index, binding in enumerate(bindings):
                    if not isinstance(binding, dict):
                        errors.append(f"{where}: field_bindings[{b_index}] is not an object")
                        continue
                    key = binding.get("constraint_key")
                    if not isinstance(key, str) or not key:
                        errors.append(f"{where}: field_bindings[{b_index}] missing constraint_key")
                    elif key in keys:
                        errors.append(f"{where}: duplicate constraint_key {key}")
                    else:
                        keys.add(key)
                    if not isinstance(binding.get("pointer"), str):
                        errors.append(f"{where}: field_bindings[{b_index}] missing pointer string")

        if "arguments" not in case:
            errors.append(f"{where}: arguments missing")

        expected = case.get("expected")
        if not isinstance(expected, dict):
            errors.append(f"{where}: expected missing")
            continue
        decision = expected.get("decision")
        reason = expected.get("reason_code")
        if decision not in ("ALLOW", "DENY"):
            errors.append(f"{where}: expected.decision must be ALLOW or DENY")
        if reason not in ALL_CODES:
            errors.append(f"{where}: expected.reason_code {reason!r} not in vocabulary")
        if decision == "ALLOW":
            if reason != ALLOW_CODE:
                errors.append(f"{where}: ALLOW must use reason_code 'authorized'")
            if not isinstance(expected.get("extracted"), dict):
                errors.append(f"{where}: ALLOW requires expected.extracted")
            elif isinstance(manifest, dict):
                keys = {b.get("constraint_key") for b in manifest.get("field_bindings", [])}
                if set(expected["extracted"]) != keys:
                    errors.append(f"{where}: extracted keys must equal declared constraint_keys")
        elif decision == "DENY":
            if reason == ALLOW_CODE:
                errors.append(f"{where}: DENY cannot use 'authorized'")
            if "extracted" in expected:
                errors.append(f"{where}: DENY must not carry expected.extracted")
        secondary = expected.get("secondary_reason_codes")
        if secondary is not None:
            if not isinstance(secondary, list) or any(code not in DENY_CODES for code in secondary):
                errors.append(f"{where}: secondary_reason_codes must be deny reason codes")
            if reason in (secondary or []):
                errors.append(f"{where}: primary reason_code must not repeat in secondary_reason_codes")

    return errors


def coverage(kat: dict[str, Any]) -> tuple[Counter, Counter, set[str]]:
    groups: Counter = Counter()
    codes: Counter = Counter()
    traversal_seen: set[str] = set()
    for case in kat["cases"]:
        groups[case["group"]] += 1
        codes[case["expected"]["reason_code"]] += 1
        if case["expected"]["reason_code"] == "path_traversal_rejected" or case["group"] == "traversal":
            try:
                for binding in case["manifest"]["field_bindings"]:
                    traversal_seen.update(
                        token for token in decode_pointer(binding["pointer"]) if token in TRAVERSAL_TOKENS
                    )
            except PointerError:
                pass
            for leaf in iter_leaf_paths(case["arguments"]):
                traversal_seen.update(token for token in leaf if token in TRAVERSAL_TOKENS)
    return groups, codes, traversal_seen


def check_coverage(kat: dict[str, Any]) -> list[str]:
    groups, codes, traversal_seen = coverage(kat)
    errors: list[str] = []
    missing_groups = [g for g in GROUPS if groups.get(g, 0) == 0]
    if missing_groups:
        errors.append(f"coverage: groups with no case: {missing_groups}")
    missing_codes = [c for c in ALL_CODES if codes.get(c, 0) == 0]
    if missing_codes:
        errors.append(f"coverage: reason codes never exercised: {missing_codes}")
    if traversal_seen != TRAVERSAL_TOKENS:
        errors.append(f"coverage: traversal tokens exercised {sorted(traversal_seen)} != {sorted(TRAVERSAL_TOKENS)}")
    return errors


# ---------------------------------------------------------------------------
# Runners
# ---------------------------------------------------------------------------

def run_self_test() -> int:
    """RFC 6901 Section 5 decoder vectors plus helper edge checks."""
    failures = 0

    rfc6901_doc = {
        "foo": ["bar", "baz"],
        "": 0,
        "a/b": 1,
        "c%d": 2,
        "e^f": 3,
        "g|h": 4,
        "i\\j": 5,
        "k\"l": 6,
        " ": 7,
        "m~n": 8,
    }
    rfc6901_vectors = [
        ("", rfc6901_doc),
        ("/foo", ["bar", "baz"]),
        ("/foo/0", "bar"),
        ("/", 0),
        ("/a~1b", 1),
        ("/c%d", 2),
        ("/e^f", 3),
        ("/g|h", 4),
        ("/i\\j", 5),
        ("/k\"l", 6),
        ("/ ", 7),
        ("/m~0n", 8),
    ]
    for pointer, expected in rfc6901_vectors:
        got = resolve(decode_pointer(pointer), rfc6901_doc)
        if got != expected:
            failures += 1
            print(f"FAIL self-test RFC 6901 vector {pointer!r}: expected {expected!r}, got {got!r}")

    def expect_raise(pointer: str) -> None:
        nonlocal failures
        try:
            decode_pointer(pointer)
        except PointerError:
            return
        failures += 1
        print(f"FAIL self-test: pointer {pointer!r} should have been rejected")

    expect_raise("/a~2b")
    expect_raise("/a~")
    expect_raise("amount")

    checks = [
        ("~01 decodes once to ~1", decode_pointer("/a~01b"), ["a~1b"]),
        ("~1 then ~0 decoded in one pass", decode_pointer("/~10"), ["/0"]),
        ("adjacent ~0~1 escapes", decode_pointer("/~0~1"), ["~/"]),
        ("empty pointer is root", decode_pointer(""), []),
        ("slash is empty key", decode_pointer("/"), [""]),
    ]
    for label, got, expected in checks:
        if got != expected:
            failures += 1
            print(f"FAIL self-test {label}: expected {expected!r}, got {got!r}")

    array_doc = {"items": [{"amount": 5}]}
    sentinel_checks = [
        ("leading-zero index invalid", resolve(["items", "01", "amount"], array_doc), INVALID_INDEX),
        ("dash index invalid", resolve(["items", "-", "amount"], array_doc), INVALID_INDEX),
        ("non-numeric index invalid", resolve(["items", "first", "amount"], array_doc), INVALID_INDEX),
        ("out-of-range index absent", resolve(["items", "2", "amount"], array_doc), ABSENT),
        ("missing key absent", resolve(["amount"], array_doc), ABSENT),
        ("scalar not descendable", resolve(["items", "0", "amount", "x"], array_doc), ABSENT),
    ]
    for label, got, expected in sentinel_checks:
        if got is not expected:
            failures += 1
            print(f"FAIL self-test {label}: got {got!r}")

    leaf_checks = [
        ({"a": [], "b": {}, "c": {"d": None}}, [("c", "d")]),
        ("root-scalar", [()]),
        ({"x": [1, True]}, [("x", "0"), ("x", "1")]),
    ]
    for doc, expected in leaf_checks:
        got = list(iter_leaf_paths(doc))
        if got != expected:
            failures += 1
            print(f"FAIL self-test leaves {doc!r}: expected {expected!r}, got {got!r}")

    ws_checks = [
        ("   ", True),
        ("\t\n\u3000 ", True),
        ("", True),
        ("  acct-1  ", False),
        ("\u00a0", True),
    ]
    for value, expected in ws_checks:
        if is_whitespace_only(value) != expected:
            failures += 1
            print(f"FAIL self-test whitespace {value!r}: expected {expected}")

    if failures:
        print(f"SELFTEST FAILED: {failures} check(s) failed.")
        return 1
    print(f"SELFTEST PASS: {len(rfc6901_vectors) + len(checks) + len(sentinel_checks) + len(leaf_checks) + len(ws_checks) + 3} checks passed.")
    return 0


def run_kat(kat_path: Path) -> int:
    try:
        kat = json.loads(kat_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"FAIL: cannot read KAT file {kat_path}: {exc}")
        return 1

    errors = lint(kat)
    if not errors:
        errors += check_coverage(kat)
    if errors:
        for error in errors:
            print(f"LINT FAIL: {error}")
        print(f"KAT LINT FAILED: {len(errors)} error(s) in {kat_path}")
        return 1

    cases = kat["cases"]
    failures = 0
    for case in cases:
        expected = case["expected"]
        got = evaluate(case["manifest"], case["arguments"])
        ok = got["decision"] == expected["decision"] and got["reason_code"] == expected["reason_code"]
        if expected["decision"] == "ALLOW":
            ok = ok and got.get("extracted") == expected.get("extracted")
        if ok:
            detail = ""
            if expected["decision"] == "ALLOW":
                detail = " extracted=" + json.dumps(got["extracted"], ensure_ascii=False, sort_keys=True)
            print(f"PASS {case['id']} [{case['group']}] {expected['decision']} {expected['reason_code']}{detail}")
        else:
            failures += 1
            print(f"FAIL {case['id']} [{case['group']}] expected={json.dumps(expected, ensure_ascii=False)} got={json.dumps(got, ensure_ascii=False)}")

    groups, codes, traversal_seen = coverage(kat)
    breakdown = ", ".join(f"{name}={groups[name]}" for name in GROUPS if groups.get(name))
    print(f"Coverage: {breakdown}; traversal_tokens={len(traversal_seen)}/3; total={len(cases)}")
    if failures:
        print(f"KAT FAILED: {failures}/{len(cases)} cases did not match their expected answer.")
        return 1
    print(f"PASS: {len(cases)}/{len(cases)} field_bindings KAT cases verified against the reference extraction.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify the WIMSE field_bindings KAT fixture set (stdlib only).")
    parser.add_argument("--kat", type=Path, default=DEFAULT_KAT, help="path to field-bindings-kat.json")
    parser.add_argument("--self-test", action="store_true", help="run RFC 6901 decoder and helper self-tests")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()
    return run_kat(args.kat)


if __name__ == "__main__":
    sys.exit(main())
