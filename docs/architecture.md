# LicenseGate architecture

```
Caller                LicenseGate                 Validators                 Public sources
  |                       |                          |                            |
  |-- open_case --------->| freeze URLs + use        |                            |
  |                       | status = OPEN            |                            |
  |-- adjudicate -------->| copy fields to memory    |                            |
  |                       |                          |-- web.render (each node) ->|
  |                       |                          |-- exec_prompt decision     |
  |                       |<---- prompt_comparative -| verdict labels must match  |
  |                       | store SETTLED + verdict  |                            |
  |-- get_case (view) --->| return on-chain state    |                            |
```

## Why this uses real GenLayer consensus

`adjudicate` does not inspect license names, SPDX identifiers, or URL path
tokens to assign `COMPATIBLE`, `INCOMPATIBLE`, or `UNCLEAR`. Input checks only
reject malformed https URLs and empty context.

The decision path is:

1. Leader and validators each call `gl.nondet.web.render` on the frozen URLs.
2. Each node calls `gl.nondet.exec_prompt` with the fetched text and the use context.
3. `gl.eq_principle.prompt_comparative` accepts the result only when the
   `verdict` field is identical.
4. After consensus, the contract parses that agreed JSON and writes it to
   storage. The stored verdict is the consensus result.

That is the opposite of a deterministic rubric that later asks a model for
commentary.

## What the contract will not do

- Hold funds or issue a license.
- Treat leader output as trusted without comparative verification.
- Re-adjudicate a settled case.
- Fetch `http://` or script URLs.
