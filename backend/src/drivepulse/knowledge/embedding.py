"""Pinned MiniLM ONNX inference; explicit download, CPU-only reads afterwards."""
import hashlib
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import urllib.request
import weakref

import numpy as np

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
DIMENSIONS = 384
FILES = {
    "model.onnx": "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
}
ENCODING = "minilm-onnx-mask-mean-l2-v1"


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def setup_model(directory):
    """Only this explicit preparation function accesses the model network URLs."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for name, expected in FILES.items():
        target = directory / name
        if target.exists():
            if sha256(target) != expected:
                raise ValueError(f"Embedding artifact conflict: {name}")
            continue
        remote = "onnx/model.onnx" if name == "model.onnx" else name
        url = f"https://huggingface.co/{MODEL_ID}/resolve/{REVISION}/{remote}"
        temporary = directory / (name + ".partial")
        with urllib.request.urlopen(url, timeout=180) as response:
            with temporary.open("wb") as output:
                while block := response.read(1024 * 1024):
                    output.write(block)
        if sha256(temporary) != expected:
            temporary.unlink()
            raise ValueError(f"Embedding artifact checksum mismatch: {name}")
        temporary.replace(target)


class NativeEmbedder:
    def __init__(self, directory):
        from tokenizers import Tokenizer
        import onnxruntime as ort
        directory = Path(directory)
        for name, expected in FILES.items():
            if not (directory / name).is_file() or sha256(directory / name) != expected:
                raise ValueError("Run setup-model first; embedding artifact unavailable or corrupt")
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        # Do not silently truncate identifiers/units from reviewed passages.
        self.tokenizer.no_truncation()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(directory / "model.onnx"), options,
                                            providers=["CPUExecutionProvider"])
        self.metadata = {"model_id": MODEL_ID, "revision": REVISION, "dimensions": DIMENSIONS,
                         "encoding": ENCODING, "max_tokens": 256, "artifact_sha256": FILES,
                         "onnxruntime": ort.__version__}

    def encode(self, texts):
        if not texts:
            return np.empty((0, DIMENSIONS), dtype=np.float32)
        vectors = []
        for start in range(0, len(texts), 8):
            encodings = self.tokenizer.encode_batch(texts[start:start + 8])
            if any(len(e.ids) > 256 for e in encodings):
                raise ValueError("Embedding input exceeds 256 tokens; split at a reviewed boundary")
            inputs = {"input_ids": np.array([e.ids for e in encodings], dtype=np.int64),
                      "attention_mask": np.array([e.attention_mask for e in encodings], dtype=np.int64),
                      "token_type_ids": np.array([e.type_ids for e in encodings], dtype=np.int64)}
            inputs = {i.name: inputs[i.name] for i in self.session.get_inputs()}
            output = self.session.run(None, inputs)[0]
            mask = np.array([e.attention_mask for e in encodings], dtype=np.float32)[..., None]
            pooled = (output * mask).sum(axis=1) / mask.sum(axis=1).clip(min=1)
            pooled /= np.linalg.norm(pooled, axis=1, keepdims=True).clip(min=1e-12)
            if pooled.shape[1] != DIMENSIONS or not np.isfinite(pooled).all():
                raise ValueError("Invalid embedding output")
            vectors.extend(pooled.astype(np.float32))
        return np.asarray(vectors, dtype=np.float32)


def stop_worker(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)
    for pipe in (process.stdin, process.stdout, process.stderr):
        if pipe:
            pipe.close()


class Embedder:
    """One bounded local worker avoids ONNX/LightGBM Windows native-DLL collisions.

    Only document/query text enters the worker, never structured telemetry or SHAP.
    No server, network transport or embedding framework is introduced.
    """
    def __init__(self, directory):
        directory = Path(directory).resolve()
        for name, expected in FILES.items():
            if not (directory / name).is_file() or sha256(directory / name) != expected:
                raise ValueError("Run setup-model first; embedding artifact unavailable or corrupt")
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(str(Path(p).resolve()) for p in sys.path if p)
        self.process = subprocess.Popen(
            [sys.executable, "-m", "drivepulse.knowledge.worker", str(directory)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", env=env,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        self._finalizer = weakref.finalize(self, stop_worker, self.process)
        self.lock = threading.Lock()
        try:
            self.metadata = self._read()["metadata"]
        except Exception:
            self.close()
            raise

    def _read(self):
        result = queue.Queue(maxsize=1)
        thread = threading.Thread(target=lambda: result.put(self.process.stdout.readline()), daemon=True)
        thread.start()
        try:
            line = result.get(timeout=30)
        except queue.Empty:
            self.close()
            raise ValueError("Local CPU embedding worker timed out") from None
        if not line:
            raise ValueError("Local CPU embedding worker stopped; check pinned retrieval dependencies")
        payload = json.loads(line)
        if "error" in payload:
            raise ValueError(payload["error"])
        return payload

    def encode(self, texts):
        if not isinstance(texts, list) or len(texts) > 256 or any(not isinstance(t, str) or len(t) > 4096 for t in texts):
            raise ValueError("Embedding batch must contain at most 256 bounded strings")
        if not texts:
            return np.empty((0, DIMENSIONS), dtype=np.float32)
        with self.lock:
            if self.process.poll() is not None:
                raise ValueError("Local CPU embedding worker unavailable")
            self.process.stdin.write(json.dumps(texts, ensure_ascii=False) + "\n")
            self.process.stdin.flush()
            vectors = np.asarray(self._read()["vectors"], dtype=np.float32)
        if vectors.shape != (len(texts), DIMENSIONS) or not np.isfinite(vectors).all():
            raise ValueError("Invalid local CPU embedding output")
        return vectors

    def close(self):
        self._finalizer()
