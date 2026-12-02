# LicenseGate

A GenLayer Intelligent Contract and public site that settles **inbound open-source license compatibility** from live public web sources.

A caller freezes two official https pages (a base license or policy, and a candidate license) plus a stated use. When `adjudicate` runs, GenLayer validators independently render those pages and use Optimistic Democracy comparative consensus (`gl.eq_principle.prompt_comparative`) to agree on `COMPATIBLE`, `INCOMPATIBLE`, or `UNCLEAR`. The contract stores that agreed verdict. It does not consult a license-name matrix, and an LLM is not used only to explain a precomputed result.

This is an evidence reading of public texts. **It is not legal advice, not a license, and not a professional opinion.**

This design addresses the Builder Projects #41 rejection of Git Escrow Court: a qualifying project needs meaningful GenLayer consensus to evaluate unstructured evidence and determine the on-chain result.

## Live deployment (Studionet, chain 61999)

- Contract: [`0xe2c275f3078F48099c749Bedd00ef68F0046c296`](https://explorer-studio.genlayer.com/address/0xe2c275f3078F48099c749Bedd00ef68F0046c296)
- Deploy transaction: [`0x0f190cf63739d6b5b56e4cc5b250ec5ba8a54fad0cdca6c0e0e983f8ad048ea5`](https://explorer-studio.genlayer.com/tx/0x0f190cf63739d6b5b56e4cc5b250ec5ba8a54fad0cdca6c0e0e983f8ad048ea5) — `FINALIZED`, `MAJORITY_AGREE`, leader execution `SUCCESS`
- Deployer: `0xcd1DabF73cC80EDeE8BA664c34A5d636b6e407f9`
- Contract source SHA-256: `0bcc7a5e0fecedf9a6134013096fe90cedbd75dc48915aa053fd9a7d463250e7`
- RPC: `https://studio.genlayer.com/api`
- Explorer: https://explorer-studio.genlayer.com
- Source: https://github.com/ytao7420-cmyk/licensegate
- Public site: https://licensegate.vercel.app

Verified on-chain read-back after the consensus writes finalized:

| Case | Sources | Verdict | Consensus write | Status |
| --- | --- | --- | --- | --- |
| `lg-1` | [MIT](https://spdx.org/licenses/MIT.html) + [Apache-2.0](https://spdx.org/licenses/Apache-2.0.html) | `COMPATIBLE` | [`0x12da7a3612c09222b6081d7b8dbcc024f6d8b1281f5eca52b5fa6d97edf234c4`](https://explorer-studio.genlayer.com/tx/0x12da7a3612c09222b6081d7b8dbcc024f6d8b1281f5eca52b5fa6d97edf234c4) | `FINALIZED` / `MAJORITY_AGREE` / leader `SUCCESS` |
| `lg-2` | [MIT](https://spdx.org/licenses/MIT.html) + [GPL-3.0-only](https://spdx.org/licenses/GPL-3.0-only.html) | `INCOMPATIBLE` | [`0x23ed3f536e09e72fe528a7b86677e08e67cbe5e5054142e7c072e18d48e92fc5`](https://explorer-studio.genlayer.com/tx/0x23ed3f536e09e72fe528a7b86677e08e67cbe5e5054142e7c072e18d48e92fc5) | `FINALIZED` / `MAJORITY_AGREE` / leader `SUCCESS` |

`get_case` on both ids returns `SETTLED` plus the validator-agreed rationale and source quotes. The same contract stored opposite verdicts for two official SPDX pages, which is what comparative consensus produced — not a hardcoded license matrix. Full receipts are in `artifacts/evidence.json`.

## Architecture

```
open_case        ->  freeze two https sources + use context (verdict empty)
adjudicate       ->  each validator: web.render + exec_prompt
                 ->  prompt_comparative requires an identical verdict label
                 ->  store SETTLED + the agreed verdict, quotes, and rationale
get_case / views ->  public read-back of that consensus state
```

Details: [docs/architecture.md](docs/architecture.md).

## Reproduce tests

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
npm install
npm test
npm run build
```

The Python tests run the contract against a local stub. They prove input validation, the one-shot settlement path, and — critically — that a MIT + Apache-2.0 case still stores `INCOMPATIBLE` when consensus returns that label. The frontend tests check that the site targets Studionet 61999 and that secrets are not embedded.

## Repository layout

- `contracts/license_gate.py` — Intelligent Contract
- `tests/` — contract and frontend tests
- `web/src/` — public site source (live Studionet read-back)
- `artifacts/` — deployment and evidence records (no keys)
- `docs/` — architecture notes

## Disclaimer

LicenseGate does not authenticate page authorship, does not move funds, and does not replace counsel. Demo cases use public SPDX license pages.
