"""Explicit reviewed-document preparation and lookup; no LLM or serving-time writes."""
import argparse
import json
import os
from pathlib import Path

import psycopg

from .configuration import DEFAULT_INDEX_ID, close_index, load_index, validate_index_id


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('command', choices=['setup-model', 'verify-sources', 'ingest', 'search', 'resolve', 'evaluate', 'evaluate-coverage'])
    parser.add_argument('--corpus', type=Path, default=Path('../knowledge'))
    parser.add_argument('--index-id', default=os.environ.get('DRIVEPULSE_KNOWLEDGE_INDEX_ID', DEFAULT_INDEX_ID))
    parser.add_argument('--retriever', choices=['bm25', 'minilm'], default=os.environ.get('DRIVEPULSE_KNOWLEDGE_RETRIEVER', 'bm25'),
                        help='Preparation profile; serving reads the persisted index profile')
    parser.add_argument('--model-dir', type=Path)
    parser.add_argument('--query')
    parser.add_argument('--drive-model')
    parser.add_argument('--top-k', type=int, default=5)
    parser.add_argument('--chunk-id')
    parser.add_argument('--split', choices=['development', 'held_out'], default='development')
    args = parser.parse_args()
    if os.environ.get('DRIVEPULSE_KNOWLEDGE_INDEX') and args.command not in ('setup-model', 'verify-sources'):
        parser.error('Replace the legacy SQLite path with DRIVEPULSE_KNOWLEDGE_INDEX_ID; see knowledge/README.md')
    index_id = validate_index_id(args.index_id)
    database_url = os.environ.get('DRIVEPULSE_DATABASE_URL')
    model_dir = args.model_dir or os.environ.get('DRIVEPULSE_EMBEDDING_DIR')
    if args.command == 'setup-model':
        from .embedding import setup_model
        model_dir = Path(model_dir or args.corpus / 'processed/model')
        setup_model(model_dir)
        result = {'model_prepared': str(model_dir), 'scope': 'optional legacy MiniLM'}
    elif args.command == 'verify-sources':
        from .verification import verify_sources
        result = verify_sources(args.corpus)
    else:
        if not database_url:
            parser.error('Set DRIVEPULSE_DATABASE_URL privately; PostgreSQL knowledge commands require a migrated database')
        if args.command == 'ingest':
            if args.retriever == 'bm25':
                from .bm25 import ingest
                result = {'index_id': index_id, 'retriever': 'bm25', **ingest(args.corpus, database_url, index_id=index_id)}
            else:
                from .embedding import Embedder
                from .index import ingest
                embedder = Embedder(Path(model_dir or args.corpus / 'processed/model'))
                try:
                    result = {'index_id': index_id, 'retriever': 'minilm', **ingest(args.corpus, database_url, embedder, index_id=index_id)}
                finally:
                    embedder.close()
        else:
            index = load_index(database_url, index_id, model_dir)
            try:
                if args.command == 'search':
                    if not args.query:
                        parser.error('search requires --query')
                    result = index.search(args.query, args.top_k, args.drive_model).model_dump()
                elif args.command == 'resolve':
                    if not args.chunk_id:
                        parser.error('resolve requires --chunk-id')
                    result = index.resolve(args.chunk_id)
                elif args.command == 'evaluate':
                    from .verification import evaluate
                    result = evaluate(index, args.corpus / 'evaluation-questions.json')
                else:
                    from .coverage_evaluation import evaluate_coverage
                    result = evaluate_coverage(index, args.corpus / 'coverage-evaluation.json', args.split)
            finally:
                close_index(index)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except psycopg.Error:
        raise SystemExit('Knowledge PostgreSQL operation failed; check private database settings, migrations and the index ID; no credentials are printed') from None
