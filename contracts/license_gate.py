# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""LicenseGate — inbound license compatibility, settled by GenLayer consensus.

Validators independently fetch two public sources and decide whether those
texts are COMPATIBLE, INCOMPATIBLE, or UNCLEAR for a stated use. The stored
verdict is that consensus result. The contract never maps license names or
URL strings to an outcome, and it never asks an LLM only to comment on a
precomputed decision.

This is an evidence reading of public texts, not legal advice.
"""

from __future__ import annotations

import json
import typing
from dataclasses import dataclass

from genlayer import *


ALLOWED_VERDICTS = ("COMPATIBLE", "INCOMPATIBLE", "UNCLEAR")
MAX_URL_LEN = 500
MAX_CONTEXT_LEN = 2000
MAX_PAGE_CHARS = 12000
MAX_QUOTE_LEN = 400
MAX_RATIONALE_LEN = 800

CONSENSUS_PRINCIPLE = (
    "The verdict field must be exactly one of COMPATIBLE, INCOMPATIBLE, or UNCLEAR, "
    "and must be identical between leader and validator. Quotes and rationale may "
    "differ in wording but must support the same verdict and be grounded in the "
    "fetched source texts. If a source cannot be read or is not license or policy "
    "text, the verdict must be UNCLEAR. Do not invent quotes or legal conclusions "
    "beyond the provided texts."
)


def normalize_https_url(url: str, label: str) -> str:
    if not isinstance(url, str):
        raise Exception(f"{label} must be a string URL")
    cleaned = url.strip()
    if len(cleaned) < 12 or len(cleaned) > MAX_URL_LEN:
        raise Exception(f"{label} URL length is invalid")
    if not cleaned.lower().startswith("https://"):
        raise Exception(f"{label} must be an https URL")
    lowered = cleaned.lower()
    if any(token in lowered for token in (" ", "\n", "\r", "\t", "javascript:", "data:", "@")):
        raise Exception(f"{label} URL contains forbidden characters")
    if cleaned.lower() == "https://":
        raise Exception(f"{label} URL is incomplete")
    host_and_path = cleaned[8:]
    if "." not in host_and_path.split("/")[0]:
        raise Exception(f"{label} URL host is invalid")
    return cleaned


def normalize_context(use_context: str) -> str:
    if not isinstance(use_context, str):
        raise Exception("use_context must be text")
    cleaned = use_context.strip()
    if len(cleaned) < 8 or len(cleaned) > MAX_CONTEXT_LEN:
        raise Exception("use_context length is invalid")
    return cleaned


def _clip(value: str, limit: int) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def normalize_decision(raw: typing.Any) -> dict[str, str]:
    """Deterministically parse a consensus JSON payload. Does not decide the verdict."""
    if isinstance(raw, dict):
        payload = raw
    else:
        text = str(raw or "").strip()
        if text.startswith("```"):
            text = text.strip("`")
            if text.lower().startswith("json"):
                text = text[4:]
            text = text.strip()
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            raise Exception("consensus result is not JSON")
        payload = json.loads(text[start : end + 1])
    if not isinstance(payload, dict):
        raise Exception("consensus result is not an object")
    verdict = str(payload.get("verdict", "")).strip().upper()
    if verdict not in ALLOWED_VERDICTS:
        raise Exception("consensus verdict is not an allowed label")
    return {
        "verdict": verdict,
        "base_quote": _clip(payload.get("base_quote", ""), MAX_QUOTE_LEN),
        "candidate_quote": _clip(payload.get("candidate_quote", ""), MAX_QUOTE_LEN),
        "rationale": _clip(payload.get("rationale", ""), MAX_RATIONALE_LEN),
    }


@allow_storage
@dataclass
class Case:
    opener: Address
    base_license_url: str
    candidate_license_url: str
    use_context: str
    status: str
    verdict: str
    rationale: str
    base_quote: str
    candidate_quote: str
    consensus_principle: str


class LicenseGate(gl.Contract):
    owner: Address
    cases: TreeMap[str, Case]
    case_ids: DynArray[str]
    next_index: u256

    def __init__(self):
        self.owner = gl.message.sender_address
        self.next_index = u256(0)

    def _new_id(self) -> str:
        self.next_index = self.next_index + u256(1)
        return "lg-" + str(int(self.next_index))

    @gl.public.write
    def open_case(
        self,
        base_license_url: str,
        candidate_license_url: str,
        use_context: str,
    ) -> None:
        base = normalize_https_url(base_license_url, "base")
        candidate = normalize_https_url(candidate_license_url, "candidate")
        if base.lower() == candidate.lower():
            raise Exception("base and candidate URLs must differ")
        context = normalize_context(use_context)
        case_id = self._new_id()
        self.cases[case_id] = Case(
            opener=gl.message.sender_address,
            base_license_url=base,
            candidate_license_url=candidate,
            use_context=context,
            status="OPEN",
            verdict="",
            rationale="",
            base_quote="",
            candidate_quote="",
            consensus_principle="",
        )
        self.case_ids.append(case_id)

    @gl.public.write
    def adjudicate(self, case_id: str) -> None:
        if case_id not in self.cases:
            raise Exception("unknown case")
        stored = self.cases[case_id]
        if stored.status != "OPEN":
            raise Exception("case already settled")

        # Copy into ordinary Python values. Nondeterministic blocks cannot read storage.
        base_url = str(stored.base_license_url)
        candidate_url = str(stored.candidate_license_url)
        use_context = str(stored.use_context)
        principle = CONSENSUS_PRINCIPLE

        def evaluate() -> str:
            def fetch(url: str) -> str:
                try:
                    page = gl.nondet.web.render(url, mode="text")
                    if isinstance(page, (bytes, bytearray)):
                        page = page.decode("utf-8", "replace")
                    text = str(page or "").strip()
                    if not text:
                        return "[FETCH_FAILED] empty page"
                    return text[:MAX_PAGE_CHARS]
                except Exception as exc:
                    return "[FETCH_FAILED] " + type(exc).__name__

            base_text = fetch(base_url)
            candidate_text = fetch(candidate_url)
            prompt = f"""You are reading two public web sources to assess open-source license compatibility for a stated use. This is an evidence reading of the fetched texts, not legal advice and not a license.

Intended use:
{use_context}

Base license or policy URL:
{base_url}

Base source text:
{base_text}

Candidate license URL:
{candidate_url}

Candidate source text:
{candidate_text}

Return ONLY compact JSON with these keys:
- verdict: exactly COMPATIBLE, INCOMPATIBLE, or UNCLEAR
- base_quote: a short quote from the base source, or empty if the source could not be read
- candidate_quote: a short quote from the candidate source, or empty if the source could not be read
- rationale: one or two sentences explaining the verdict from the texts

Rules:
- COMPATIBLE if the fetched texts reasonably allow the intended use together.
- INCOMPATIBLE if the fetched texts reasonably prohibit or conflict for that use.
- UNCLEAR if a source failed to load, is unrelated, or is insufficient to decide.
- Never invent quotes that do not appear in the fetched texts.
"""
            raw = gl.nondet.exec_prompt(prompt)
            return json.dumps(normalize_decision(raw), sort_keys=True, ensure_ascii=False)

        # Leader and validators each fetch the sources and produce a decision.
        # Comparative consensus accepts the result only when the verdict labels match.
        agreed = gl.eq_principle.prompt_comparative(evaluate, principle)
        decision = normalize_decision(agreed)

        stored.status = "SETTLED"
        stored.verdict = decision["verdict"]
        stored.rationale = decision["rationale"]
        stored.base_quote = decision["base_quote"]
        stored.candidate_quote = decision["candidate_quote"]
        stored.consensus_principle = principle

    @gl.public.view
    def get_owner(self) -> Address:
        return self.owner

    @gl.public.view
    def case_count(self) -> u256:
        return self.next_index

    @gl.public.view
    def list_case_ids(self) -> DynArray[str]:
        return self.case_ids

    @gl.public.view
    def get_case(self, case_id: str) -> dict:
        if case_id not in self.cases:
            raise Exception("unknown case")
        item = self.cases[case_id]
        return {
            "id": case_id,
            "opener": item.opener,
            "base_license_url": item.base_license_url,
            "candidate_license_url": item.candidate_license_url,
            "use_context": item.use_context,
            "status": item.status,
            "verdict": item.verdict,
            "rationale": item.rationale,
            "base_quote": item.base_quote,
            "candidate_quote": item.candidate_quote,
            "consensus_principle": item.consensus_principle,
        }

    @gl.public.view
    def get_settlement(self, case_id: str) -> dict:
        item = self.get_case(case_id)
        return {
            "id": item["id"],
            "status": item["status"],
            "verdict": item["verdict"],
            "rationale": item["rationale"],
        }
