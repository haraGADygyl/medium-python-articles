# Hand edits after generation (2026-12-12)

The READMEs were edited by hand after `make_readmes.py` wrote them; rerunning it loses these:

- spec, spec2–spec6: "A command that answers with an error changes nothing: ..." before "When several things are wrong".
- spec3–spec6: after "text outside it is not an integer." the sentence "Wherever an argument must be an integer (an index, a count, a time, a delta), text that is not one answers `ERR not an integer`; range rules such as "at least 0" are checked after that."
- spec3–spec6: `LPOP key count` now says "(`count` is an integer, else `ERR not an integer`, of at least 0, else `ERR invalid count`)" (also patched in make_readmes.py).
- spec5–spec6: `EXPIREAT` `time` now says "an integer (else `ERR not an integer`) of at least 0 (else `ERR invalid time`, an argument check)".

Reason: chain calibration showed three agents (two models, two languages) reading "an integer of at least 0, else ERR invalid count" as covering non-integers too.
