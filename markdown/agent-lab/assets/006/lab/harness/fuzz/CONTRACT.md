# Fuzz generator contract

`fuzz/<project>.py` is a standalone Python 3.12 module (standard library only) with:

- `generate(rng: random.Random) -> dict`: one case, built only from `rng`, as
  `{"files": {name: text}, "steps": [{"args": [...], "stdin": text or None}], "kind": "short-label"}`.
  Steps run in order in one fresh folder, so a later step can read a file an earlier one wrote.
  Same seed, same case.
- `stderr_key(text: str) -> str`: the part of standard error the README fixes exactly (for example
  `error: 3:7:`), dropping free wording. Return "" when nothing is fixed.

Two programs agree on a case when every step gives the same stdout, exit code and `stderr_key`.
Expected answers come from 003's phase-6 reference, so a case must have **one** right answer under
the README. Where the README leaves a choice open, do not generate that input; list it in
`AVOIDED`, a module-level list of strings.
