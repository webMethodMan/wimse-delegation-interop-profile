from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = ROOT / "conformance" / "fixtures"
OUT_FILE = ROOT / "docs" / "fixtures" / "vectors.json"


def _extract_expected(data: dict[str, Any]) -> dict[str, Any]:
    expected = data.get("expected")
    return expected if isinstance(expected, dict) else {}


def _extract_reason_code(data: dict[str, Any], expected: dict[str, Any]) -> str | None:
    for candidate in (data.get("reason_code"), expected.get("reason_code")):
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    return None


def _extract_decision(data: dict[str, Any], expected: dict[str, Any]) -> str:
    raw = data.get("decision") or expected.get("decision") or ""
    return str(raw).upper()


def _extract_status(data: dict[str, Any], expected: dict[str, Any], decision: str) -> int:
    raw = data.get("status") if data.get("status") is not None else expected.get("http_status")
    if isinstance(raw, int):
        return raw
    return 403 if decision == "DENY" else 200


def build_vector_entry(path: Path, data: dict[str, Any]) -> dict[str, Any]:
    expected = _extract_expected(data)
    decision = _extract_decision(data, expected)
    reason_code = _extract_reason_code(data, expected)

    explicit_reason = data.get("reason")
    if isinstance(explicit_reason, str) and explicit_reason.strip() and explicit_reason.strip().lower() not in {"denied", "allowed", "ok"}:
        reason = explicit_reason.strip()
    else:
        reason = reason_code or ("denied" if decision == "DENY" else "ok")

    category = data.get("category")
    if not category:
        category = "Negative Conformance" if decision == "DENY" else "Positive Conformance"

    summary = data.get("summary")
    if not isinstance(summary, str):
        summary = ""

    rel_source = path.relative_to(ROOT).as_posix()

    return {
        "id": data.get("id", path.stem),
        "title": data.get("title", path.stem),
        "decision": decision,
        "status": _extract_status(data, expected, decision),
        "category": category,
        "summary": summary,
        "reason": reason,
        "reason_code": reason_code,
        "sourcefile": rel_source,
        "payload": data,
    }


def main() -> None:
    fixture_paths = sorted(FIXTURES_DIR.rglob("*.json"))
    vectors: list[dict[str, Any]] = []

    for path in fixture_paths:
        if path.name == "vectors.json":
            continue
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict) or "id" not in data:
            continue
        vectors.append(build_vector_entry(path, data))

    vectors.sort(key=lambda item: str(item["id"]))

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with OUT_FILE.open("w", encoding="utf-8") as handle:
        json.dump(vectors, handle, indent=2)
        handle.write("\n")

    print(f"Wrote {len(vectors)} vectors to {OUT_FILE}")


if __name__ == "__main__":
    main()