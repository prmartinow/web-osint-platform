import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared import vector_contract as vc


DOC = "sha256:" + "a" * 64
QUERY = "sha256:" + "b" * 64
SPACE = "sha256:" + "c" * 64
PIN = {"id": SPACE, "document_prompt_hash": DOC, "query_prompt_hash": QUERY}
CONFIG = {"params": {"vectors": {"text": {"size": 2}}},
          "metadata": {vc.METADATA_KEY: {"text": PIN}}}
CONTRACT = {"schema_version": 1, "id": SPACE, "input_prompt_hash": DOC, "dimensions": 2}


class CompatibilityTests(unittest.TestCase):
    def test_role_specific_pins(self):
        vc.verify(CONFIG, "text", CONTRACT, [0, 1], "document")
        vc.verify(CONFIG, "text", {**CONTRACT, "input_prompt_hash": QUERY}, [0, 1], "query")
        with self.assertRaises(vc.ContractError):
            vc.verify(CONFIG, "text", CONTRACT, [0, 1], "query")

    def test_equal_width_model_change_and_missing_legacy_pins_fail(self):
        with self.assertRaises(vc.ContractError):
            vc.verify(CONFIG, "text", {**CONTRACT, "id": DOC}, [0, 1], "document")
        with self.assertRaises(vc.ContractError):
            vc.verify({**CONFIG, "metadata": {}}, "text", CONTRACT, [0, 1], "document")

    def test_width_must_match_collection_and_returned_vector(self):
        with self.assertRaises(vc.ContractError):
            vc.verify(CONFIG, "text", CONTRACT, [0], "document")

    def test_resolve_concrete_collection_before_read_or_write(self):
        replies = [{"result": {"aliases": [{"alias_name": "current", "collection_name": "green"}]}},
                   {"result": {"config": CONFIG}}]
        with patch.object(vc, "fetch", side_effect=replies) as fetch:
            url, cfg = vc.resolve_collection("http://test", "current", 2)
        self.assertEqual(fetch.call_args.args[0], "http://test/collections/green")
        self.assertEqual((url, cfg), ("http://test/collections/green", CONFIG))
