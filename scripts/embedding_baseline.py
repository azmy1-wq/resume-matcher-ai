"""Score a pure embedding search on the golden set, to compare it with the hybrid matcher.

    pip install onnxruntime==1.32.0 tokenizers==1.0.1
    python scripts/embedding_baseline.py                # dev split
    python scripts/embedding_baseline.py --final-test   # test split; every run is logged

The ranker is the cosine similarity of all-MiniLM-L6-v2 vectors. It reads the same raw text as the
TF-IDF baseline. The first run downloads the model (83 MB, CPU only) and checks its hash.

This is a baseline with nothing to tune: do not change it after reading the test split.
"""

import argparse
import hashlib
import io
import json
import tarfile
import urllib.request
from pathlib import Path

import numpy as np
import onnxruntime
from tokenizers import CompiledTokenizer, Tokenizer, Truncation

from matcher.ranking import evaluate

MODEL = "all-MiniLM-L6-v2"
MODEL_URL = f"https://chroma-onnx-models.s3.amazonaws.com/{MODEL}/onnx.tar.gz"
MODEL_SHA256 = "913d7300ceae3b2dbc2c50d1de4baacab4be7b9380491c27fab7418616a16ec3"
CACHE_DIR = Path.home() / ".cache" / "resume-matcher-ai" / MODEL
MAX_TOKENS = 256  # the model's own limit; longer text is cut


def load_model() -> tuple[CompiledTokenizer, onnxruntime.InferenceSession]:
    files = {name: CACHE_DIR / name for name in ("tokenizer.json", "model.onnx")}
    if not all(path.exists() for path in files.values()):
        with urllib.request.urlopen(MODEL_URL) as response:
            archive = response.read()
        if hashlib.sha256(archive).hexdigest() != MODEL_SHA256:
            raise SystemExit("the downloaded model does not match its expected hash")
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            for name, path in files.items():
                path.write_bytes(tar.extractfile(f"onnx/{name}").read())
    tokenizer = Tokenizer.from_file(str(files["tokenizer.json"])).compile()
    return tokenizer, onnxruntime.InferenceSession(files["model.onnx"])


def embedding_ranker() -> evaluate.Ranker:
    tokenizer, session = load_model()

    def embed(text: str) -> np.ndarray:
        encoded = tokenizer.encode(text, padding=None, truncation=Truncation(max_length=MAX_TOKENS))
        ids = np.array([encoded.ids], dtype=np.int64)
        inputs = {
            "input_ids": ids,
            "attention_mask": np.ones_like(ids),
            "token_type_ids": np.zeros_like(ids),
        }
        mean = session.run(None, inputs)[0][0].mean(axis=0)
        return mean / np.linalg.norm(mean)

    def rank(job: dict, candidates: list[dict]) -> list[float]:
        wanted = embed(evaluate._job_text(job))
        return [float(embed(evaluate._resume(candidate)) @ wanted) for candidate in candidates]

    return rank


def main() -> None:
    parser = argparse.ArgumentParser(description="Score a pure embedding search.")
    parser.add_argument(
        "--final-test", action="store_true", help="score the held-out test split and log the run"
    )
    final_test = parser.parse_args().final_test

    queries = evaluate.load_split(final_test)
    scores = evaluate.run_ranker(embedding_ranker(), queries)
    labels = [[pair["label"] for pair in pairs] for _, pairs in queries]
    ranked = list(zip(labels, scores))
    result = {
        "precision_at_5": float(np.mean([evaluate.precision_at_k(*pair) for pair in ranked])),
        "ndcg_at_10": float(np.mean([evaluate.ndcg_at_k(*pair) for pair in ranked])),
    }
    if final_test:
        evaluate._log_test_run(
            {"model_version": MODEL, "rankers": {"Baseline: embedding search": result}}
        )
    print(f"{MODEL}: " + json.dumps({name: round(value, 4) for name, value in result.items()}))
    for name, (accuracy, total) in evaluate._slices(queries, scores).items():
        print(f"- {name}: {accuracy:.3f} of {total} comparisons")


if __name__ == "__main__":
    main()
