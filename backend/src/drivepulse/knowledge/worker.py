"""Private stdio CPU embedding worker. No backend imports or network downloads."""
import json
import sys

from .embedding import NativeEmbedder


def main():
    try:
        embedder = NativeEmbedder(sys.argv[1])
    except Exception as error:
        print(json.dumps({"error": str(error)}), flush=True)
        return
    print(json.dumps({"metadata": embedder.metadata}), flush=True)
    for line in sys.stdin:
        try:
            texts = json.loads(line)
            if not isinstance(texts, list) or len(texts) > 256 or any(not isinstance(t, str) or len(t) > 4096 for t in texts):
                raise ValueError("Invalid bounded embedding request")
            vectors = embedder.encode(texts)
            print(json.dumps({"vectors": vectors.tolist()}), flush=True)
        except Exception as error:
            print(json.dumps({"error": str(error)}), flush=True)


if __name__ == "__main__":
    main()
