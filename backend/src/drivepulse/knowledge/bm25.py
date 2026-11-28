"""Deterministic local BM25 over the reviewed corpus; no model or network calls."""
from collections import Counter
import math
import re

from psycopg.types.json import Jsonb

from drivepulse.mcp.schemas import KnowledgeSearchResult, Passage
from drivepulse.storage.database import connect
from .configuration import DEFAULT_INDEX_ID, validate_index_id
from .corpus import CHUNKING_VERSION, HARDWARE, MAX_CHUNKS, digest, reviewed_corpus
from .index import (FAMILY, HARDWARE_TOPICS, MAX_QUERY, MODEL, OVERVIEW,
                    OVERVIEW_WORDS, SMART, read_connection, without_hardware_identity, words)

INDEX_VERSION = 'postgres-bm25-reviewed-v1'
RETRIEVAL = {
    'algorithm': 'bm25', 'version': 'reviewed-bm25-v1',
    'k1': 1.2, 'b': 0.75, 'minimum_score': 7.514875904697736,
    'tokenizer': 'casefold-ascii-alphanumeric-v1',
    'document_fields': ['source.title', 'section', 'text'],
    'query_terms': 'unique-sorted',
    'hardware_identity': 'filter-only-except-explicit-overview-v1',
    'boundaries': 'hardware-and-smart-v1',
    'short_queries': 'reviewed-identifier-definition-v1',
    'overview': 'hardware-overview-v1',
}
DEFINITION_WORDS = set('what is are does do the a an mean means meaning definition define explain describe tell me about of for smart attribute raw value values unit units'.split())


def tokens(text):
    return re.findall(r'[a-z0-9]+', text.casefold())


class BM25:
    """Corpus statistics are shared across hardware filters, as in the evaluation."""
    def __init__(self, chunks):
        self.chunks = chunks
        self.documents = [tokens(c['source']['title'] + '\n' + c['section'] + '\n' + c['text']) for c in chunks]
        self.counts = [Counter(document) for document in self.documents]
        self.frequency = Counter(term for document in self.documents for term in set(document))
        self.average_length = sum(map(len, self.documents)) / len(self.documents)

    def scores(self, query):
        terms = sorted(set(tokens(query)))
        result = []
        for document, counts in zip(self.documents, self.counts):
            contributions = []
            for term in terms:
                tf = counts[term]
                if not tf:
                    continue
                df = self.frequency[term]
                idf = math.log(1 + (len(self.documents) - df + 0.5) / (df + 0.5))
                denominator = tf + RETRIEVAL['k1'] * (1 - RETRIEVAL['b'] + RETRIEVAL['b'] * len(document) / self.average_length)
                contributions.append(idf * tf * (RETRIEVAL['k1'] + 1) / denominator)
            result.append(math.fsum(contributions))
        return result


def configuration(conn, index_id):
    row = conn.execute('SELECT record,sha256,chunk_count FROM knowledge_indexes WHERE index_id=%s', (index_id,)).fetchone()
    if row is None:
        raise ValueError('Knowledge index not prepared; run migrations and explicit knowledge ingest')
    record = row['record']
    if digest(record) != row['sha256']:
        raise ValueError('Stored index configuration checksum mismatch')
    if record.get('index_version') != INDEX_VERSION or record.get('retrieval') != RETRIEVAL or record.get('embedding') is not None:
        raise ValueError('Incompatible BM25 index settings; prepare a new versioned index')
    return record, row['chunk_count']


def validated_rows(rows, count):
    if not 1 <= count <= MAX_CHUNKS or len(rows) != count:
        raise ValueError('Stored passage count mismatch')
    result = []
    for row in rows:
        chunk = row['record']
        if chunk.get('chunk_id') != row['chunk_id'] or digest(chunk) != row['sha256']:
            raise ValueError('Stored passage checksum mismatch')
        if row['embedding'] is not None or row['embedding_sha256'] is not None:
            raise ValueError('BM25 index unexpectedly contains embeddings')
        result.append((chunk, None))
    return result


def ingest(root, url, *, index_id=DEFAULT_INDEX_ID):
    validate_index_id(index_id)
    sources, chunks, fingerprint = reviewed_corpus(root)
    record = {'index_version': INDEX_VERSION, 'chunking_version': CHUNKING_VERSION,
              'corpus_sha256': fingerprint, 'retrieval': RETRIEVAL, 'embedding': None}
    with connect(url) as conn:
        conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', ('drivepulse:knowledge:' + index_id,))
        previous = conn.execute('SELECT record,sha256,chunk_count FROM knowledge_indexes WHERE index_id=%s', (index_id,)).fetchone()
        if previous:
            if previous['record'] != record or previous['sha256'] != digest(record) or previous['chunk_count'] != len(chunks):
                raise ValueError('Conflicting immutable corpus/index configuration; choose a new index ID/version')
            rows = conn.execute('SELECT chunk_id,record,sha256,embedding,embedding_sha256 FROM knowledge_chunks WHERE index_id=%s ORDER BY chunk_id LIMIT %s', (index_id, MAX_CHUNKS + 1)).fetchall()
            persisted = validated_rows(rows, len(chunks))
            expected = {c['chunk_id']: c for c in chunks}
            if any(expected.get(chunk['chunk_id']) != chunk for chunk, _ in persisted):
                raise ValueError('Conflicting persisted chunks')
            return {'sources': len(sources), 'chunks': len(chunks), 'inserted': 0, 'unchanged': len(chunks)}
        conn.execute('INSERT INTO knowledge_indexes VALUES (%s,%s,%s,%s)', (index_id, Jsonb(record), digest(record), len(chunks)))
        for chunk in chunks:
            conn.execute('INSERT INTO knowledge_chunks VALUES (%s,%s,%s,%s,NULL,NULL)',
                         (index_id, chunk['chunk_id'], Jsonb(chunk), digest(chunk)))
    return {'sources': len(sources), 'chunks': len(chunks), 'inserted': len(chunks), 'unchanged': 0}


class BM25Index:
    def __init__(self, url, *, index_id=DEFAULT_INDEX_ID):
        self.url, self.index_id = url, validate_index_id(index_id)
        with read_connection(url) as conn:
            self.configuration, self.chunk_count = configuration(conn, index_id)

    def close(self):
        """No worker or persistent connection is owned by this index."""

    def _rows(self):
        with read_connection(self.url) as conn:
            record, count = configuration(conn, self.index_id)
            if record != self.configuration or count != self.chunk_count:
                raise ValueError('Index configuration changed after startup')
            rows = conn.execute('SELECT chunk_id,record,sha256,embedding,embedding_sha256 FROM knowledge_chunks WHERE index_id=%s ORDER BY chunk_id LIMIT %s',
                                (self.index_id, MAX_CHUNKS + 1)).fetchall()
        return validated_rows(rows, count)

    def resolve(self, chunk_id):
        for chunk, _ in self._rows():
            if chunk['chunk_id'] == chunk_id:
                return chunk
        raise ValueError('Unknown citation/chunk identity')

    def search(self, query, top_k=5, drive_model=None):
        if not isinstance(query, str) or not query.strip() or len(query) > MAX_QUERY:
            raise ValueError('query must contain 1..512 characters')
        if type(top_k) is not int or not 1 <= top_k <= 10:
            raise ValueError('top_k must be between 1 and 10')
        query = query.strip()
        def empty(reason):
            return KnowledgeSearchResult(query=query, results=[], no_relevant_results=True, reason=reason,
                corpus_version=self.configuration['corpus_sha256'], searched_hardware=[] if not drive_model else [drive_model])
        if drive_model is not None and drive_model not in HARDWARE:
            return empty('unsupported_hardware_in_reviewed_corpus')
        aliases = {model.split()[1][:4]: model for model in HARDWARE}
        named = {'TOSHIBA ' + model.upper() for model in MODEL.findall(query)}
        families = {family.upper() for family in FAMILY.findall(query)}
        if families - set(aliases) or named - set(HARDWARE):
            return empty('unsupported_hardware_in_reviewed_corpus')
        named.update(aliases[family] for family in families)
        if re.search(r'\b(?:SAMSUNG|SEAGATE|WDC|WESTERN\s+Digital|NVME|SSD|ST\d{5}\w*)\b', query, re.I):
            return empty('unsupported_hardware_in_reviewed_corpus')
        if drive_model and named and named != {drive_model}:
            return empty('query_and_selected_hardware_mismatch; use separate calls per model')
        if len(named) > 1:
            return empty('multiple_models_use_separate_bounded_calls')
        selected = {drive_model} if drive_model else named
        subject = without_hardware_identity(query)
        overview = bool(selected) and (not words(subject) or OVERVIEW.search(subject)) and words(subject) <= OVERVIEW_WORDS
        specification_lookup = bool(selected) and bool(words(subject)) and words(subject) <= OVERVIEW_WORDS
        # Hardware selects eligible manuals; matching its name does not support
        # an unrelated fact such as a purchase price or screw-torque value.
        relevance_query = ' '.join(sorted(selected)) + ' capacity sector format ambient operating temperature annual workload' if overview else subject or query
        chunks = [chunk for chunk, _ in self._rows()]
        attributes = set(SMART.findall(query))
        available = {a for chunk in chunks for a in SMART.findall(' '.join(chunk['identifiers']))}
        unknown = attributes - available
        if attributes and not attributes & available:
            return empty('requested_SMART_attribute_not_reviewed; vendor encoding unavailable')
        # A short definition/units lookup is an explicit identifier request, not
        # a free-text score calibrated for longer natural-language questions.
        bare = SMART.sub('', query)
        definition = bool(attributes) and set(tokens(bare)) <= DEFINITION_WORDS
        exact_fields = {identifier.casefold() for chunk in chunks for identifier in chunk['identifiers']
                        if identifier.startswith('smart_')}
        query_words = query.casefold().split()
        field_definition = bool(query_words) and query_words[0] in exact_fields and set(query_words[1:]) <= DEFINITION_WORDS
        scores = BM25(chunks).scores(relevance_query)
        ranked = []
        for chunk, score in zip(chunks, scores):
            if selected and not selected <= set(chunk['source']['hardware']):
                continue
            if (overview or specification_lookup) and not HARDWARE_TOPICS & set(chunk['topics']):
                continue
            chunk_attributes = set(SMART.findall(' '.join(chunk['identifiers'])))
            if attributes and chunk_attributes and not attributes & chunk_attributes:
                continue
            identifier_lookup = (definition or field_definition) and bool(attributes & chunk_attributes)
            if score <= 0 or score < RETRIEVAL['minimum_score'] and not (identifier_lookup or specification_lookup):
                continue
            ranked.append((score, chunk))
        ranked.sort(key=lambda pair: (-pair[0], pair[1]['chunk_id']))
        passages = []
        for score, chunk in ranked[:top_k]:
            source = chunk['source']
            passages.append(Passage(source_id=source['source_id'], chunk_id=chunk['chunk_id'], title=source['title'],
                section=chunk['section'], page=chunk['page'], passage=chunk['text'], score=score,
                url=source['url'], local_reference=source['local_reference'], publisher=source['publisher'],
                version=source['version'], hardware=source['hardware'], reuse_constraints=source['reuse_constraints'],
                score_semantics='BM25 lexical ranking score, not factual confidence; not comparable to cosine similarity'))
        if not passages:
            return empty('no_relevant_passage_above_reviewed_bm25_cutoff; not proof no source exists')
        reason = 'bm25_candidates_only; verify passages support the requested fact'
        if unknown:
            reason += '; some_requested_SMART_attributes_not_reviewed; returned evidence is partial'
        return KnowledgeSearchResult(query=query, results=passages, no_relevant_results=False, reason=reason,
            corpus_version=self.configuration['corpus_sha256'], searched_hardware=sorted(selected) if selected else list(HARDWARE))
