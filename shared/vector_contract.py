"""Verify Qdrant named vector contracts before an inference result is used."""
import json
import re
from urllib.parse import quote
from urllib.request import urlopen


DEFAULT_QUERY_PROMPT = "Instruct: Given a web research query, retrieve relevant evidence passages that answer the query.\nQuery: "
TEXT_VECTORS = ("text_dense", "ocr_dense", "caption_dense", "account_dense")
METADATA_KEY = "local_inference_vectors_v1"


class ContractError(ValueError):
    pass


def fetch(url, timeout):
    with urlopen(url, timeout=timeout) as response:
        return json.load(response)


def resolve_collection(base, name, timeout):
    # Resolve once so an alias promotion cannot change the collection between
    # verifying its contract and reading or writing points.
    aliases = fetch(base + "/aliases", timeout)["result"]["aliases"]
    physical = next((item["collection_name"] for item in aliases if item["alias_name"] == name), name)
    url = base + "/collections/" + quote(physical, safe="")
    return url, fetch(url, timeout)["result"]["config"]


def valid_digest(value):
    return isinstance(value, str) and re.fullmatch(r"sha256:[a-f0-9]{64}", value) is not None


def verify(config, name, contract, vector, role):
    spec = config["params"]["vectors"].get(name, {})
    pin = (config.get("metadata") or {}).get(METADATA_KEY, {}).get(name)
    if not pin or not isinstance(contract, dict) or contract.get("schema_version") != 1:
        raise ContractError(f"No verified embedding contract for {name}. Initialize a matching collection or rebuild.")
    for key in ("id", "input_prompt_hash"):
        if not valid_digest(contract.get(key)):
            raise ContractError(f"Invalid inference identity for {name}")
    if pin.get("id") != contract["id"] or pin.get(role + "_prompt_hash") != contract["input_prompt_hash"]:
        raise ContractError(f"Model or {role} prompt differs from the stored {name} contract")
    if len(vector) != spec.get("size") or len(vector) != contract.get("dimensions") or not vector:
        raise ContractError(f"Embedding dimensions differ from the stored {name} schema")
