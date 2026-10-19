"""Exact reviewed-file allowlist: never crawl a repository or decode outcome files."""
import hashlib
import json
from pathlib import Path
import re

HARDWARE = ("TOSHIBA MG07ACA14TA", "TOSHIBA MG08ACA16TA")
SOURCE_IDS = (
    "toshiba-mg07-manual-r02", "toshiba-mg08-manual-r03", "smartmontools-smartctl-7-5",
    "drivepulse-model-card-v1", "drivepulse-feature-dictionary-v1", "drivepulse-shap-contract-v1",
    "drivepulse-demo-evidence-v1",
)
SOURCE_FIELDS = {"source_id", "title", "publisher", "url", "version", "reviewed_on", "hardware",
                 "topics", "reuse_constraints", "review_status", "document", "document_sha256",
                 "original_sha256", "original_url", "local_reference", "extraction"}
CHUNKING_VERSION = "reviewed-section-row-v1"
MAX_CHUNKS = 256
FORBIDDEN = ("evaluation_only/", "failure_within_7d", "case_curation_label", "date_selection_rule",
             "comparison_selection_rule", "ANTHROPIC_API_KEY", "BEGIN PRIVATE KEY")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def reviewed_corpus(root):
    root = Path(root)
    sources = json.loads((root / "sources.json").read_text(encoding="utf-8"))
    if not isinstance(sources, list) or len(sources) != len(SOURCE_IDS) or {s["source_id"] for s in sources} != set(SOURCE_IDS):
        raise ValueError("Corpus must use the explicitly registered reviewed sources")
    chunks = []
    for source in sources:
        if set(source) != SOURCE_FIELDS:
            raise ValueError("Unexpected source metadata; no repository/export manifest ingestion")
        sid = source["source_id"]
        if source["document"] != f"documents/{sid}.json" or source["review_status"] != "reviewed":
            raise ValueError("Only reviewed allowlisted documents may be ingested")
        if not source["hardware"] or not set(source["hardware"]) <= set(HARDWARE):
            raise ValueError("Invalid source hardware applicability")
        expected_hardware = {HARDWARE[0]} if sid == "toshiba-mg07-manual-r02" else {HARDWARE[1]} if sid == "toshiba-mg08-manual-r03" else set(HARDWARE)
        if set(source["hardware"]) != expected_hardware:
            raise ValueError("Source hardware applicability differs from reviewed registration")
        for key in ("publisher", "title", "version", "reviewed_on", "reuse_constraints", "original_sha256"):
            if not isinstance(source.get(key), str) or not source[key].strip():
                raise ValueError(f"Missing source metadata: {key}")
        if not (source.get("url") or source.get("local_reference")):
            raise ValueError("Citation must resolve to a URL or local document")
        path = root / source["document"]
        if path.is_symlink() or path.parent.is_symlink():
            raise ValueError("Corpus symlinks forbidden")
        body = path.read_bytes()
        if hashlib.sha256(body).hexdigest() != source["document_sha256"]:
            raise ValueError(f"Reviewed document checksum mismatch: {sid}")
        if any(term.casefold() in (canonical(source) + body.decode()).casefold() for term in FORBIDDEN):
            raise ValueError("Outcome/curation/credential content forbidden in corpus")
        passages = json.loads(body)
        seen = set()
        for passage in passages:
            if set(passage) != {"id", "section", "page", "text", "topics", "identifiers"}:
                raise ValueError("Unexpected reviewed-passage fields")
            if not re.fullmatch(r"[a-z0-9-]+", passage["id"]) or passage["id"] in seen:
                raise ValueError("Duplicate or invalid passage identity")
            seen.add(passage["id"])
            if not passage["section"] or not passage["text"] or len(passage["text"]) > 1500:
                raise ValueError("Passage must retain a bounded complete section/table row")
            if passage["page"] is not None and (type(passage["page"]) is not int or passage["page"] < 1):
                raise ValueError("Pages use positive one-based PDF page numbers")
            if not passage["topics"] or not set(passage["topics"]) <= set(source["topics"]):
                raise ValueError("Passage topics outside reviewed source coverage")
            chunk = {**passage, "chunk_id": sid + ":" + passage["id"], "source": source,
                     "chunking_version": CHUNKING_VERSION}
            chunks.append(chunk)
    if len(chunks) > MAX_CHUNKS or not chunks:
        raise ValueError("Bounded corpus size exceeded or empty")
    return sources, chunks, digest({"sources": sources, "chunks": chunks})
