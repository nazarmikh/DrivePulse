"""Explicit offline/source-download verification; never part of MCP reads."""
import hashlib
import json
from pathlib import Path
import re
import urllib.request

from .corpus import reviewed_corpus


def verify_sources(root):
    """Verify original revisions and selected table/section anchors, not entire RAG ingestion."""
    from pypdf import PdfReader
    root = Path(root)
    sources, _, _ = reviewed_corpus(root)
    cache = root / "processed" / "originals"
    cache.mkdir(parents=True, exist_ok=True)
    verified = []
    for source in sources:
        if source["local_reference"]:
            path = root.parent / source["local_reference"]
            body = path.read_bytes()
        else:
            suffix = ".pdf" if source["source_id"].startswith("toshiba-") else ".txt"
            path = cache / (source["source_id"] + suffix)
            if not path.exists():
                with urllib.request.urlopen(source["original_url"], timeout=120) as response:
                    body = response.read()
                if hashlib.sha256(body).hexdigest() != source["original_sha256"]:
                    raise ValueError("Original source changed; manual re-review required")
                path.write_bytes(body)
            body = path.read_bytes()
        if hashlib.sha256(body).hexdigest() != source["original_sha256"]:
            raise ValueError(f"Original source checksum mismatch: {source['source_id']}")
        if path.suffix == ".pdf":
            reader = PdfReader(path)
            model = source["hardware"][0].removeprefix("TOSHIBA ")
            capacity = 14 if "MG07" in model else 16
            rows = reader.pages[2].extract_text(extraction_mode="layout")
            if not re.search(rf"{model}\s+SATA-3\.3\s+{capacity}\s*TB\s+4Kn\b", rows):
                raise ValueError("Selected manufacturer table row no longer resolves")
            ambient = reader.pages[1].extract_text()
            if not re.search(r"Operating\s+5.*?55", ambient, re.S):
                raise ValueError("Operating temperature table cannot be resolved")
        elif source["source_id"].startswith("smartmontools"):
            text = body.decode()
            for anchor in ("The conversion from Raw value", "Pre-fail", "selftest"):
                if anchor not in text:
                    raise ValueError("Selected diagnostic-manual section unavailable")
        verified.append(source["source_id"])
    return {"verified_original_sources": len(verified), "source_ids": verified,
            "extraction": "reviewed manufacturer model rows and ambient table anchors; source checksums pinned"}


def evaluate(index, path):
    cases = json.loads(Path(path).read_text(encoding="utf-8"))
    results = []
    for case in cases:
        response = index.search(case["query"], case.get("top_k", 3), case.get("drive_model"))
        ids = [p.chunk_id for p in response.results]
        if case.get("expected"):
            passed = bool(set(case["expected"]) & set(ids))
        else:
            passed = response.no_relevant_results and not ids
        results.append({"id": case["id"], "passed": passed, "returned": ids, "reason": response.reason})
    return {"cases": len(results), "passed": sum(r["passed"] for r in results), "results": results,
            "scope": "expected passage retrieval on authored cases; not answer quality or hallucination reduction"}
