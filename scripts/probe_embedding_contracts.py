#!/usr/bin/env python3
"""Emit candidate index pins from synthetic calls to the selected inference server."""
import argparse
import json
import os
from pathlib import Path
import sys
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared.vector_contract import DEFAULT_QUERY_PROMPT, TEXT_VECTORS, valid_digest


def probe(url, model, prompt=None):
    body = {"model": model, "inputs": ["Synthetic contract probe"], "normalize": True}
    if prompt is not None:
        body["prompt"] = prompt
    req = Request(url.rstrip("/") + "/embed", data=json.dumps(body).encode(),
                  headers={"Content-Type": "application/json", "X-Caller": "web-osint-contract-probe"})
    with urlopen(req, timeout=None) as response:
        payload = json.load(response)
    contract = payload.get("embedding_contract") or {}
    if (contract.get("schema_version") != 1 or not valid_digest(contract.get("id"))
            or not valid_digest(contract.get("input_prompt_hash"))
            or contract.get("dimensions") != len(payload["data"][0]["embedding"])):
        raise ValueError(f"{model} returned an invalid embedding contract")
    return contract


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=["text", "vl", "both"], default="text")
    args = parser.parse_args()
    pins = {}
    for model in (("text", "vl") if args.model == "both" else (args.model,)):
        url = os.environ["LOCAL_INFERENCE_URL"]
        doc = probe(url, model)
        query = probe(url, model, os.getenv("RESEARCH_QUERY_EMBEDDING_PROMPT", DEFAULT_QUERY_PROMPT))
        if doc["id"] != query["id"]:
            raise ValueError("Model changed between document and query probes")
        for name in (TEXT_VECTORS if model == "text" else ("vl_image_dense",)):
            pins[name] = {"id": doc["id"], "dimensions": doc["dimensions"], "model": doc["model"],
                          "revision": doc["revision"], "document_prompt_hash": doc["input_prompt_hash"],
                          "query_prompt_hash": query["input_prompt_hash"]}
    print(json.dumps(pins, indent=2))


if __name__ == "__main__":
    main()
