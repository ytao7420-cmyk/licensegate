from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = ROOT / "contracts" / "license_gate.py"
SOURCE = CONTRACT_PATH.read_text(encoding="utf-8")

# Load the contract against the local genlayer stub, never a real SDK.
sys.modules.pop("genlayer", None)
sys.modules["genlayer"] = importlib.import_module("fake_genlayer")
from fake_genlayer import Address, gl, reset_stub  # noqa: E402

spec = importlib.util.spec_from_file_location("license_gate", CONTRACT_PATH)
module = importlib.util.module_from_spec(spec)
sys.modules["license_gate"] = module
assert spec.loader is not None
spec.loader.exec_module(module)
LicenseGate = module.LicenseGate
normalize_decision = module.normalize_decision
CONSENSUS_PRINCIPLE = module.CONSENSUS_PRINCIPLE

MIT = "https://spdx.org/licenses/MIT.html"
APACHE = "https://spdx.org/licenses/Apache-2.0.html"
GPL = "https://spdx.org/licenses/GPL-3.0-only.html"
CONTEXT = (
    "A proprietary closed-source SaaS wants to statically link a library shipped "
    "under the candidate license into a product whose own source is under the base license."
)


def decision_json(verdict: str, **fields: str) -> str:
    payload = {
        "verdict": verdict,
        "base_quote": fields.get("base_quote", "Permission is hereby granted"),
        "candidate_quote": fields.get("candidate_quote", "redistribution and use"),
        "rationale": fields.get("rationale", "The fetched texts allow this use."),
    }
    return json.dumps(payload)


def open_standard_case(contract: LicenseGate, base=MIT, candidate=APACHE, context=CONTEXT) -> str:
    before = int(contract.case_count())
    contract.open_case(base, candidate, context)
    return "lg-" + str(before + 1)


class LicenseGateTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_stub()
        gl.nondet.web.pages = {
            MIT: "MIT License. Permission is hereby granted, free of charge, to any person obtaining a copy.",
            APACHE: "Apache License 2.0. Redistribution and use in source and binary forms, with or without modification, are permitted.",
            GPL: "GNU GENERAL PUBLIC LICENSE Version 3. You must license the entire work as a whole under this License if you convey a covered work.",
        }
        self.contract = LicenseGate()
        self.contract.__init__()

    def test_open_case_is_open_with_empty_verdict(self) -> None:
        case_id = open_standard_case(self.contract)
        record = self.contract.get_case(case_id)
        self.assertEqual(record["status"], "OPEN")
        self.assertEqual(record["verdict"], "")
        self.assertEqual(record["base_license_url"], MIT)
        self.assertEqual(list(self.contract.list_case_ids()), [case_id])
        self.assertEqual(int(self.contract.case_count()), 1)

    def test_rejects_non_https_and_identical_urls(self) -> None:
        with self.assertRaises(Exception):
            self.contract.open_case("http://spdx.org/licenses/MIT.html", APACHE, CONTEXT)
        with self.assertRaises(Exception):
            self.contract.open_case("javascript:alert(1)", APACHE, CONTEXT)
        with self.assertRaises(Exception):
            self.contract.open_case(MIT, MIT, CONTEXT)
        with self.assertRaises(Exception):
            self.contract.open_case(MIT, APACHE, "short")
        self.assertEqual(int(self.contract.case_count()), 0)

    def test_adjudicate_stores_consensus_result(self) -> None:
        case_id = open_standard_case(self.contract)
        gl.nondet.exec_prompt  # ensure attribute exists
        gl.nondet.next_prompt_result = decision_json("COMPATIBLE")
        self.contract.adjudicate(case_id)
        record = self.contract.get_case(case_id)
        self.assertEqual(record["status"], "SETTLED")
        self.assertEqual(record["verdict"], "COMPATIBLE")
        self.assertIn("fetched texts", record["rationale"])
        self.assertEqual(record["consensus_principle"], CONSENSUS_PRINCIPLE)
        self.assertIs(gl.eq_principle.last_fn is not None, True)
        self.assertEqual(gl.eq_principle.last_principle, CONSENSUS_PRINCIPLE)
        self.assertEqual(len(gl.nondet.prompts), 1)
        self.assertIn(MIT, gl.nondet.prompts[0])
        self.assertIn(APACHE, gl.nondet.prompts[0])
        self.assertIn(CONTEXT, gl.nondet.prompts[0])

    def test_verdict_comes_from_consensus_not_license_names(self) -> None:
        """MIT + Apache URLs must still store INCOMPATIBLE if consensus says so."""
        case_id = open_standard_case(self.contract)
        gl.nondet.next_prompt_result = decision_json(
            "INCOMPATIBLE",
            rationale="The leader and validators agreed the intended use is forbidden by these texts.",
        )
        self.contract.adjudicate(case_id)
        record = self.contract.get_case(case_id)
        self.assertEqual(record["verdict"], "INCOMPATIBLE")
        self.assertNotIn("hardcoded", record["rationale"].lower())

    def test_unclear_when_fetch_fails_and_consensus_says_unclear(self) -> None:
        case_id = open_standard_case(self.contract, candidate="https://example.com/not-a-license")
        gl.nondet.web.fail_urls.add("https://example.com/not-a-license")
        gl.nondet.next_prompt_result = decision_json(
            "UNCLEAR",
            candidate_quote="",
            rationale="The candidate source could not be read, so the texts are insufficient.",
        )
        self.contract.adjudicate(case_id)
        self.assertEqual(self.contract.get_settlement(case_id)["verdict"], "UNCLEAR")
        self.assertIn("[FETCH_FAILED]", gl.nondet.prompts[0])

    def test_cannot_adjudicate_twice_or_unknown(self) -> None:
        case_id = open_standard_case(self.contract)
        gl.nondet.next_prompt_result = decision_json("COMPATIBLE")
        self.contract.adjudicate(case_id)
        with self.assertRaises(Exception):
            self.contract.adjudicate(case_id)
        with self.assertRaises(Exception):
            self.contract.adjudicate("lg-missing")

    def test_normalize_decision_accepts_fenced_json(self) -> None:
        raw = """```json
        {"verdict": "compatible", "base_quote": "a", "candidate_quote": "b", "rationale": "c"}
        ```"""
        self.assertEqual(normalize_decision(raw)["verdict"], "COMPATIBLE")
        with self.assertRaises(Exception):
            normalize_decision({"verdict": "YES"})

    def test_source_uses_comparative_web_consensus(self) -> None:
        self.assertIn("gl.eq_principle.prompt_comparative", SOURCE)
        self.assertIn("gl.nondet.web.render", SOURCE)
        self.assertIn("gl.nondet.exec_prompt", SOURCE)
        self.assertNotIn("prompt_non_comparative", SOURCE)
        lowered = SOURCE.lower()
        # No deterministic license-name matrix that assigns a verdict.
        self.assertNotIn('if "mit" in', lowered)
        self.assertNotIn("license_matrix", lowered)
        self.assertNotIn("hardcoded", lowered)
        # Verdict is assigned only from the normalized consensus payload.
        assign_block = SOURCE.split("def adjudicate")[1]
        self.assertIn('stored.verdict = decision["verdict"]', assign_block)
        self.assertNotIn("COMPATIBLE if", assign_block.split("def evaluate")[0])


if __name__ == "__main__":
    unittest.main()
