"""Versioned PostgreSQL document storage with unchanged bounded hybrid retrieval."""
import hashlib
import re
from contextlib import contextmanager

import numpy as np
from psycopg.types.json import Jsonb

from drivepulse.mcp.schemas import KnowledgeSearchResult, Passage
from drivepulse.storage.database import connect
from .corpus import digest, reviewed_corpus, HARDWARE, MAX_CHUNKS, CHUNKING_VERSION
from .configuration import LEGACY_INDEX_ID as DEFAULT_INDEX_ID, validate_index_id

INDEX_VERSION = "postgres-f32-cosine-hybrid-v2"
MAX_QUERY = 512
MIN_COSINE = 0.30
TOPICS = {
    "capacity": r"capacity|terabyte|\btb\b",
    "sector_format": r"sector|4kn|512e|sata|format",
    "temperature": r"temperature|ambient|celsius|thermal|heat",
    "workload": r"workload|550|transferred|transfer.*year",
    "smart_units": r"smart|raw|normaliz|attribute|pending|reallocat|crc|encoding|spin.up",
    "smart_thresholds": r"threshold|pre.fail|when.failed",
    "diagnostic": r"smartctl|self.test|diagnostic",
    "model_limits": r"probabilit|uncalibr|model|failure|maintenance|financial|savings|diagnosis|calibrat|risk|score|chance|repair|flag|alert|cooldown|emission",
    "feature_history": r"history|gap|consecut|slope|ols|delta|missing|null|rolling|mean_|max_|std_|positive.changes|since.last.increase",
    "demo_context": r"telemetry|observ|warm.?up|histor|date|window|blank|absent|zero|fleet|population|emitt|emission|cooldown|suppression|next week|future|snapshot|serial",
    "shap_scale": r"shap|log.odds|contribut|baseline|sigmoid",
}
SMART = re.compile(r"smart(?:\s+attribute)?[_\s]+(\d+)", re.I)
RECIPE = re.compile(r"(?:delta_(?:1|7|30)d|slope_(?:7|30)d|(?:mean|max|std|positive_changes)_(?:7|30)d|days_since_last_increase_30d)", re.I)
MODEL = re.compile(r"\bMG\d{2}[A-Z]{3}\d{2}[A-Z]{2,3}\b", re.I)
FAMILY = re.compile(r"\bMG\d{2}\b", re.I)
HARDWARE_TOPICS = {"capacity", "sector_format", "temperature", "workload"}
OVERVIEW = re.compile(r"\b(?:specifications?|specs?|details?|overview|information|info|describe|description|summary)\b|tell\s+me\s+about", re.I)
OVERVIEW_WORDS = set("specifications specification specs spec details detail overview information info describe description tell give provide please more some general key brief summary drive drives disk disks hard hdd hardware technical product this its model on show list me about capacity interface sector format ambient operating temperature range annual workload rating ratings sata 4kn tb".split())


def without_hardware_identity(query):
    # Hardware identifies the eligible source, not evidence for an unrelated fact.
    return re.sub(r"\bTOSHIBA\b", "", FAMILY.sub("", MODEL.sub("", query)), flags=re.I).strip()



@contextmanager
def read_connection(url):
    """A consistent read-only view, with no schema/index creation on retrieval."""
    with connect(url) as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        yield conn


def _configuration(conn, index_id, embedder):
    row = conn.execute("SELECT record,sha256,chunk_count FROM knowledge_indexes WHERE index_id=%s", (index_id,)).fetchone()
    if row is None:
        raise ValueError("Knowledge index not prepared; run migrations and explicit knowledge ingest")
    configuration = row['record']
    if digest(configuration) != row['sha256']:
        raise ValueError("Stored index configuration checksum mismatch")
    if configuration.get('index_version') != INDEX_VERSION or configuration.get('embedding') != embedder.metadata:
        raise ValueError("Incompatible embedding/index settings")
    return configuration, row['chunk_count']


def _validated_rows(rows, dimensions, expected_count):
    if len(rows) > MAX_CHUNKS:
        raise ValueError("Index exceeds bounded chunk count")
    if len(rows) != expected_count:
        raise ValueError("Stored passage count mismatch")
    result = []
    for row in rows:
        if row['embedding'] is None or row['embedding_sha256'] is None:
            raise ValueError("Invalid stored embedding")
        chunk, blob = row['record'], bytes(row['embedding'])
        if chunk.get('chunk_id') != row['chunk_id'] or digest(chunk) != row['sha256']:
            raise ValueError("Stored passage checksum mismatch")
        if len(blob) != dimensions * 4 or hashlib.sha256(blob).hexdigest() != row['embedding_sha256']:
            raise ValueError("Invalid stored embedding")
        vector = np.frombuffer(blob, dtype='<f4')
        if not np.isfinite(vector).all() or not np.isclose(np.linalg.norm(vector), 1, atol=1e-5):
            raise ValueError("Invalid stored embedding")
        result.append((chunk, vector))
    return result


def ingest(root, url, embedder, *, index_id=DEFAULT_INDEX_ID):
    validate_index_id(index_id)
    sources, chunks, fingerprint = reviewed_corpus(root)
    configuration = {"index_version": INDEX_VERSION, "chunking_version": CHUNKING_VERSION,
                     "corpus_sha256": fingerprint, "embedding": embedder.metadata}
    with connect(url) as conn:
        # Serialize preparation of one identity; concurrent repeats become verified no-ops.
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ('drivepulse:knowledge:' + index_id,))
        previous = conn.execute("SELECT record,sha256,chunk_count FROM knowledge_indexes WHERE index_id=%s", (index_id,)).fetchone()
        if previous:
            if previous['record'] != configuration or previous['sha256'] != digest(configuration) or previous['chunk_count'] != len(chunks):
                raise ValueError("Conflicting immutable corpus/index configuration; choose a new index ID/version")
            rows = conn.execute("SELECT chunk_id,record,sha256,embedding,embedding_sha256 FROM knowledge_chunks WHERE index_id=%s ORDER BY chunk_id LIMIT %s", (index_id, MAX_CHUNKS + 1)).fetchall()
            try:
                persisted = _validated_rows(rows, embedder.metadata['dimensions'], len(chunks))
            except ValueError:
                raise ValueError("Conflicting persisted chunks") from None
            expected = {c['chunk_id']: c for c in chunks}
            if any(expected.get(chunk['chunk_id']) != chunk for chunk, _ in persisted):
                raise ValueError("Conflicting persisted chunks")
            return {"sources": len(sources), "chunks": len(chunks), "inserted": 0, "unchanged": len(chunks)}
        texts = [c['source']['title'] + '\n' + c['section'] + '\n' + c['text'] for c in chunks]
        vectors = np.asarray(embedder.encode(texts), dtype='<f4')
        if vectors.shape != (len(chunks), embedder.metadata['dimensions']):
            raise ValueError("Unexpected document embedding shape")
        if not np.isfinite(vectors).all() or not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5):
            raise ValueError("Invalid document embeddings")
        conn.execute("INSERT INTO knowledge_indexes VALUES (%s,%s,%s,%s)", (index_id, Jsonb(configuration), digest(configuration), len(chunks)))
        for chunk, vector in zip(chunks, vectors):
            blob = vector.tobytes()
            conn.execute("INSERT INTO knowledge_chunks VALUES (%s,%s,%s,%s,%s,%s)", (index_id, chunk['chunk_id'], Jsonb(chunk), digest(chunk), blob, hashlib.sha256(blob).hexdigest()))
    return {"sources": len(sources), "chunks": len(chunks), "inserted": len(chunks), "unchanged": 0}


def words(text):
    return set(re.findall(r"[a-z0-9_]+", text.casefold())) - {"the", "a", "is", "are", "of", "what", "for", "in", "to", "and", "does", "how", "can", "i", "my"}


class KnowledgeIndex:
    def __init__(self, url, embedder, *, index_id=DEFAULT_INDEX_ID):
        self.url = url
        self.index_id = validate_index_id(index_id)
        self.embedder = embedder
        with read_connection(self.url) as conn:
            self.configuration, self.chunk_count = _configuration(conn, self.index_id, embedder)

    def close(self):
        self.embedder.close()

    def _rows(self):
        with read_connection(self.url) as conn:
            configuration, count = _configuration(conn, self.index_id, self.embedder)
            if configuration != self.configuration or count != self.chunk_count:
                raise ValueError("Index configuration changed after startup")
            rows = conn.execute("SELECT chunk_id,record,sha256,embedding,embedding_sha256 FROM knowledge_chunks WHERE index_id=%s ORDER BY chunk_id LIMIT %s", (self.index_id, MAX_CHUNKS + 1)).fetchall()
        return _validated_rows(rows, self.embedder.metadata['dimensions'], count)

    def resolve(self, chunk_id):
        for chunk, _ in self._rows():
            if chunk["chunk_id"] == chunk_id:
                return chunk
        raise ValueError("Unknown citation/chunk identity")

    def search(self, query, top_k=5, drive_model=None):
        if not isinstance(query, str) or not query.strip() or len(query) > MAX_QUERY:
            raise ValueError("query must contain 1..512 characters")
        if type(top_k) is not int or not 1 <= top_k <= 10:
            raise ValueError("top_k must be between 1 and 10")
        query = query.strip()
        def empty(reason):
            return KnowledgeSearchResult(query=query, results=[], no_relevant_results=True, reason=reason,
                corpus_version=self.configuration["corpus_sha256"], searched_hardware=[] if not drive_model else [drive_model])
        if drive_model is not None and drive_model not in HARDWARE:
            return empty("unsupported_hardware_in_reviewed_corpus")
        named = {"TOSHIBA " + m.upper() for m in MODEL.findall(query)}
        aliases = {model.split()[1][:4]: model for model in HARDWARE}
        families = {m.upper() for m in FAMILY.findall(query)}
        if families - set(aliases):
            return empty("unsupported_hardware_in_reviewed_corpus")
        named.update(aliases[family] for family in families)
        if named - set(HARDWARE):
            return empty("unsupported_hardware_in_reviewed_corpus")
        if re.search(r"\b(?:SAMSUNG|SEAGATE|WDC|WESTERN\s+DIGITAL|NVME|SSD|ST\d{5}\w*)\b", query, re.I):
            return empty("unsupported_hardware_in_reviewed_corpus")
        if drive_model and named and named != {drive_model}:
            return empty("query_and_selected_hardware_mismatch; use separate calls per model")
        if len(named) > 1:
            return empty("multiple_models_use_separate_bounded_calls")
        selected = {drive_model} if drive_model else named
        topics = {t for t, pattern in TOPICS.items() if re.search(pattern, query, re.I)}
        subject = without_hardware_identity(query)
        overview = bool(selected) and (not words(subject) or OVERVIEW.search(subject)) and words(subject) <= OVERVIEW_WORDS
        if overview:
            topics = HARDWARE_TOPICS
            relevance_query = " ".join(sorted(selected)) + " capacity sector format ambient operating temperature annual workload"
        else:
            # Unfamiliar wording still reaches semantic search. In that fallback,
            # an exact model identifier cannot by itself make an unrelated fact relevant.
            relevance_query = subject if not topics and subject else query
        fallback = not topics
        attributes = set(SMART.findall(query))
        rows = self._rows()
        available = set(a for c, _ in rows for a in SMART.findall(" ".join(c["identifiers"])))
        unknown_attributes = attributes - available
        if attributes and not attributes & available:
            return empty("requested_SMART_attribute_not_reviewed; vendor encoding unavailable")
        query_vector = self.embedder.encode([relevance_query])[0]
        ranked = []
        for chunk, vector in rows:
            source = chunk["source"]
            if selected and not selected <= set(source["hardware"]):
                continue
            if topics and not topics & set(chunk["topics"]):
                continue
            chunk_attrs = set(SMART.findall(" ".join(chunk["identifiers"])))
            # Attribute-free interpretation/history contracts can support another part
            # of a SMART question. Never substitute a different numbered attribute.
            if attributes and chunk_attrs and not attributes & chunk_attrs:
                continue
            cosine = float(np.dot(query_vector, vector))
            text = chunk["text"] + " " + chunk["section"]
            lexical = len(words(relevance_query) & words(text)) / max(len(words(relevance_query)), 1)
            if cosine < MIN_COSINE:
                continue
            # A retrieval signal, never factual confidence. IDs strengthen exact matching.
            recipe_match = bool(set(RECIPE.findall(query.casefold())) & set(RECIPE.findall(" ".join(chunk["identifiers"]).casefold())))
            score = 0.8 * cosine + 0.2 * lexical + (0.15 if attributes & chunk_attrs else 0) + (0.15 if recipe_match else 0)
            ranked.append((score, chunk))
        ranked.sort(key=lambda r: (-r[0], r[1]["chunk_id"]))
        passages = []
        for score, chunk in ranked[:top_k]:
            source = chunk["source"]
            passages.append(Passage(source_id=source["source_id"], chunk_id=chunk["chunk_id"], title=source["title"],
                section=chunk["section"], page=chunk["page"], passage=chunk["text"], score=score,
                url=source["url"], local_reference=source["local_reference"], publisher=source["publisher"],
                version=source["version"], hardware=source["hardware"], reuse_constraints=source["reuse_constraints"]))
        if not passages:
            return empty("no_relevant_passage_above_reviewed_retrieval_cutoff; not proof no source exists")
        return KnowledgeSearchResult(query=query, results=passages, no_relevant_results=False,
            reason="; ".join(filter(None, [
                "semantic_fallback_candidates_only; verify the passages support the requested fact" if fallback else None,
                "some_requested_SMART_attributes_not_reviewed; returned evidence is partial" if unknown_attributes else None,
            ])) or None,
            corpus_version=self.configuration["corpus_sha256"], searched_hardware=sorted(selected) if selected else list(HARDWARE))
