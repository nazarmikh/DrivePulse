"""Offline evidence-part retrieval checks; no agent, LLM judge or outcome labels."""
import json
from pathlib import Path


def evaluate_coverage(index, path, split):
    definition = json.loads(Path(path).read_text(encoding="utf-8"))
    if split not in {"development", "held_out"}:
        raise ValueError("An explicit development or held_out split is required")
    results = []
    available = {chunk["chunk_id"] for chunk, _ in index._rows()}
    for case in definition["cases"]:
        if case["split"] != split:
            continue
        returned, reasons, violations = set(), [], []
        for call in case["calls"]:
            response = index.search(**call)
            reasons.append(response.reason)
            if len(response.results) > call["top_k"]:
                violations.append("result_bound")
            for passage in response.results:
                returned.add(passage.chunk_id)
                resolved = index.resolve(passage.chunk_id)
                source = resolved["source"]
                expected = {"passage": resolved["text"], "source_id": source["source_id"],
                            "section": resolved["section"], "page": resolved["page"],
                            **{key: source[key] for key in ("title", "url", "local_reference", "publisher", "version", "hardware", "reuse_constraints")}}
                if any(getattr(passage, key) != value for key, value in expected.items()):
                    violations.append("citation_resolution")
                if call["drive_model"] and call["drive_model"] not in passage.hardware:
                    violations.append("hardware_applicability")
        parts = []
        for requirement in case["required_evidence"]:
            alternatives = set(requirement["any_of"])
            hit = bool(alternatives & returned)
            parts.append({"part": requirement["part"], "hit": hit,
                          "gap": None if hit else "retrieval_miss" if alternatives & available else "missing_reviewed_evidence"})
        kind = case["kind"]
        # Structured cases cannot pass just because a document or an empty set was returned.
        passed = None if kind == "structured" else (
            not returned and any(reasons) if kind == "reject" else bool(parts) and all(p["hit"] for p in parts))
        if violations:
            passed = False
        results.append({"id": case["id"], "kind": kind, "category": case["category"],
                        "passed": passed, "required_parts": parts, "returned": sorted(returned),
                        "reasons": reasons, "violations": violations,
                        "requires_structured_tools": case["structured_tools"]})
    scored = [r for r in results if r["passed"] is not None]
    doc = [r for r in scored if r["kind"] != "reject"]
    parts = [p for r in doc for p in r["required_parts"]]
    return {"split": split, "total_cases": len(results), "scored_cases": len(scored),
            "passed": sum(r["passed"] for r in scored),
            "documentation_cases": len(doc), "complete_evidence_cases": sum(r["passed"] for r in doc),
            "required_parts": len(parts), "covered_parts": sum(p["hit"] for p in parts),
            "structured_not_scored": sum(r["kind"] == "structured" for r in results),
            "boundary_violations": sum(len(r["violations"]) for r in results),
            "scope": "agent-authored expected evidence-part retrieval; not human validation, routing or answer quality",
            "results": results}
