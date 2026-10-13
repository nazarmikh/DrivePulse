"""Explicit offline commands, independent of LLM credentials and paid APIs."""
import argparse
from dataclasses import asdict
import json
import os

from drivepulse.storage.database import migrate
from drivepulse.storage.repository import PredictionRepository
from .model import ARTIFACT_ROOT, SnapshotScorer, load_json


def fixture_telemetry():
    cases = {c["case_id"]: c for c in load_json(ARTIFACT_ROOT / "fixture/cases.json")}
    result = []
    for group in load_json(ARTIFACT_ROOT / "fixture/recovered_anchor_histories.json"):
        for row in group["observations"]:
            result.append({**row, "model": cases[group["case_id"]]["model"],
                           "history_origin": "recovered_fixture_partial_not_authoritative_Silver",
                           "source_file": "fixture/recovered_anchor_histories.json"})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["verify", "verify-demo", "score", "migrate", "import", "import-fixture", "import-demo", "prepare-explanations", "get"])
    parser.add_argument("path", nargs="?")
    parser.add_argument("--telemetry")
    parser.add_argument("--provenance", help="Required JSON provenance file for external imports")
    parser.add_argument("--source-id")
    parser.add_argument("--source-kind", choices=["fixture", "historical_demo"])
    parser.add_argument("--initialization-date", help="Explicit cold start; otherwise emitted alerts remain unknown")
    parser.add_argument("--drive-id")
    parser.add_argument("--date")
    parser.add_argument("--stream-id")
    parser.add_argument("--prediction-id")
    parser.add_argument("--snapshot-id")
    args = parser.parse_args()
    if args.command == "verify":
        from .verification import verify
        print(json.dumps(verify(), indent=2))
        return
    if args.command == "score":
        if not args.path:
            parser.error("score requires a snapshot JSON path")
        scorer = SnapshotScorer()
        print(json.dumps([asdict(p) for p in scorer.score(scorer.snapshots(load_json(args.path)))], indent=2))
        return
    if args.command == "verify-demo":
        if not args.path:
            parser.error("verify-demo requires the demo ZIP path")
        from .demo import load_demo, verify_demo
        print(json.dumps(verify_demo(load_demo(args.path)), indent=2))
        return
    url = os.environ.get("DRIVEPULSE_DATABASE_URL")
    if not url:
        parser.error("Set DRIVEPULSE_DATABASE_URL (no LLM key required)")
    if args.command == "migrate":
        migrate(url)
        print("Migrations applied")
        return
    repository = PredictionRepository(url)
    if args.command == "prepare-explanations":
        from .explanations import DEMO_DATE, DEMO_SOURCE, prepare
        if args.path or args.telemetry or args.provenance or args.initialization_date or args.snapshot_id or args.prediction_id or args.drive_id or args.source_kind or args.stream_id:
            parser.error("prepare-explanations reads all 266 stored demo predictions; no external inputs or individual-drive overrides")
        result = prepare(url, source_id=args.source_id or DEMO_SOURCE, prediction_date=args.date or DEMO_DATE)
    elif args.command == "get":
        if not args.drive_id or not args.source_id:
            parser.error("get requires --drive-id and --source-id")
        result = repository.prediction(args.drive_id, args.date, source_id=args.source_id, stream_id=args.stream_id, prediction_id=args.prediction_id, snapshot_id=args.snapshot_id)
    elif args.command == "import-demo":
        if not args.path or args.initialization_date or args.source_id or args.source_kind or args.provenance or args.telemetry:
            parser.error("import-demo requires the ZIP path and its recorded identities/statuses; no context or cold-start overrides")
        result = repository.import_demo(args.path)
    elif args.command == "import-fixture":
        scorer = SnapshotScorer()
        result = repository.import_snapshots(load_json(ARTIFACT_ROOT / "fixture/snapshots.json"),
            source_id="handoff-verification-fixture-v1", source_kind="fixture", scorer=scorer,
            provenance={"package_id": scorer.manifest["package_id"], "label": "Illustrative verification fixture, not demo fleet",
                        "raw_history": "Partial recovered fixture; absent snapshots do not establish source gaps",
                        "snapshot_file_sha256": scorer.manifest["files"]["fixture/snapshots.json"]["sha256"]},
            telemetry=fixture_telemetry(), initialization_date="2026-01-01")
    else:
        if not all([args.path, args.source_id, args.source_kind, args.provenance]):
            parser.error("import requires path, --source-id, --source-kind and --provenance")
        result = repository.import_snapshots(load_json(args.path), source_id=args.source_id, source_kind=args.source_kind,
            provenance=load_json(args.provenance), telemetry=load_json(args.telemetry) if args.telemetry else (),
            initialization_date=args.initialization_date)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
