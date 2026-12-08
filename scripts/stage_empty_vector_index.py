#!/usr/bin/env python3
"""Provision a versioned replacement for an empty index, retaining both physical collections."""
import argparse
import json
import re
from pathlib import Path

import init_qdrant as qdrant
from shared.vector_contract import METADATA_KEY, TEXT_VECTORS, valid_digest


def provision(source, target, alias, pins, apply=False):
    names = (source, target, alias)
    if len(set(names)) != 3 or not all(re.fullmatch(r"[a-zA-Z0-9_-]+", n) for n in names):
        raise ValueError("Provide three distinct physical and alias names using letters, digits, _, or -")
    if set(pins) != set(TEXT_VECTORS) | {"vl_image_dense"}:
        raise ValueError("Supply verified text and visual contracts for every named vector")
    specs = {}
    for name, pin in pins.items():
        if not all(valid_digest(pin.get(k)) for k in ("id", "revision", "document_prompt_hash", "query_prompt_hash")):
            raise ValueError(f"{name} has no verified artifact and prompt identities")
        if type(pin.get("dimensions")) is not int or pin["dimensions"] <= 0 or not pin.get("model"):
            raise ValueError(f"{name} has no valid model or width")
        specs[name] = {"size": pin["dimensions"], "distance": "Cosine"}
    marker = {"source": source, "alias": alias}
    metadata = {METADATA_KEY: pins, "empty_index_upgrade_v1": marker}
    request = qdrant.request
    physical = {r["name"] for r in request("GET", "/collections")["result"]["collections"]}
    aliases = {r["alias_name"]: r["collection_name"] for r in request("GET", "/aliases")["result"]["aliases"]}
    if source not in physical or target in aliases or alias in physical or aliases.get(alias, target) != target:
        raise ValueError("Source must be physical and destination names must be new or belong to this upgrade")

    def require_empty_source():
        if request("POST", f"/collections/{source}/points/count", {"exact": True})["result"]["count"] != 0:
            raise ValueError("Source contains points. A populated index needs a backfill and quality evaluation.")

    def verify_target():
        conf = request("GET", f"/collections/{target}")["result"]["config"]
        if (conf["params"]["vectors"] != specs or
                any((conf.get("metadata") or {}).get(k) != v for k, v in metadata.items())):
            raise ValueError("Existing target belongs to a different upgrade or has different contracts")

    require_empty_source()
    if target in physical:
        verify_target()
    if not apply:
        return
    if target not in physical:
        request("PUT", f"/collections/{target}", {"vectors": specs, "on_disk_payload": True, "metadata": metadata})
    verify_target()
    qdrant.ensure_payload_indexes(target)
    require_empty_source()
    if alias not in aliases:
        request("POST", "/collections/aliases", {"actions": [
            {"create_alias": {"alias_name": alias, "collection_name": target}}
        ]})
    after = request("GET", "/aliases")["result"]["aliases"]
    if not any(a["alias_name"] == alias and a["collection_name"] == target for a in after):
        raise RuntimeError("Alias readback differs from requested upgrade")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url", required=True)
    p.add_argument("--source", required=True)
    p.add_argument("--target", required=True)
    p.add_argument("--alias", required=True)
    p.add_argument("--contracts", type=Path, required=True)
    p.add_argument("--apply", action="store_true", help="create the physical target and add its alias")
    args = p.parse_args()
    qdrant.BASE_URL = args.url.rstrip("/")
    provision(args.source, args.target, args.alias, json.loads(args.contracts.read_text()), args.apply)
    print(("Prepared" if args.apply else "Validated") + f" {args.alias} → {args.target}. Source retained: {args.source}")


if __name__ == "__main__":
    main()
