"""Explicit reproducible local knowledge setup; no LLM or database credentials."""
import argparse
import json
from pathlib import Path

from .embedding import Embedder, setup_model
from .index import KnowledgeIndex, ingest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["setup-model", "verify-sources", "ingest", "search", "resolve", "evaluate", "evaluate-coverage"])
    parser.add_argument("--corpus", type=Path, default=Path("../knowledge"))
    parser.add_argument("--index", type=Path)
    parser.add_argument("--model-dir", type=Path)
    parser.add_argument("--query")
    parser.add_argument("--drive-model")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--chunk-id")
    parser.add_argument("--split", choices=["development", "held_out"], default="development")
    args = parser.parse_args()
    index_path = args.index or args.corpus / "processed" / "index.sqlite3"
    model_dir = args.model_dir or args.corpus / "processed" / "model"
    if args.command == "setup-model":
        setup_model(model_dir)
        result = {"model_prepared": str(model_dir)}
    elif args.command == "verify-sources":
        from .verification import verify_sources
        result = verify_sources(args.corpus)
    else:
        embedder = Embedder(model_dir)
        if args.command == "ingest":
            result = ingest(args.corpus, index_path, embedder)
        else:
            index = KnowledgeIndex(index_path, embedder)
            if args.command == "search":
                if not args.query:
                    parser.error("search requires --query")
                result = index.search(args.query, args.top_k, args.drive_model).model_dump()
            elif args.command == "resolve":
                if not args.chunk_id:
                    parser.error("resolve requires --chunk-id")
                result = index.resolve(args.chunk_id)
            elif args.command == "evaluate":
                from .verification import evaluate
                result = evaluate(index, args.corpus / "evaluation-questions.json")
            else:
                from .coverage_evaluation import evaluate_coverage
                result = evaluate_coverage(index, args.corpus / "coverage-evaluation.json", args.split)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
