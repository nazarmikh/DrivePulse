"""The model's ordered input features, read from the frozen and checksummed feature schema."""
import hashlib
import json
from pathlib import Path

HANDOFF = Path(__file__).parent / "handoff"
SCHEMA = "contracts/feature_schema.json"


def input_features(root: Path = HANDOFF) -> dict:
    """Return the schema's pipeline version, its ordered (position, name, meaning) features and the stored data it excludes.

    The file is checked against the handoff manifest first, so a modified schema is refused."""
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))["files"][SCHEMA]
    body = (root / SCHEMA).read_bytes()
    if len(body) != manifest["bytes"] or hashlib.sha256(body).hexdigest() != manifest["sha256"]:
        raise ValueError(f"Artifact checksum mismatch: {SCHEMA}")
    schema = json.loads(body)
    features = [(f["position"], f["name"], f["meaning"]) for f in schema["ordered_features"]]
    if [position for position, _, _ in features] != list(range(len(features))):
        raise ValueError("Feature schema positions are not consecutive from zero")
    excluded = ["SMART 191 (stored telemetry)", "drive capacity (stored metadata)"] if schema["no_predictive_capacity_or_SMART191"] else []
    return {"pipeline_version": schema["pipeline_version"], "features": features, "not_model_inputs": excluded}
