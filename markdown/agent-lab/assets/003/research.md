# Research notes (2026-12-12, research subagent; every item opened and confirmed by it, re-check before quoting)

## Rewrites with measured claims
- uv: 8–10x faster than pip/pip-tools without cache, 80–115x warm — Charlie Marsh, Astral, 2024-02-15, https://astral.sh/blog/uv (vendor; Trio deps; no hardware stated)
- Ruff: "10-100x faster than existing linters (like Flake8) and formatters (like Black)" — Astral README, https://github.com/astral-sh/ruff
- ty: "10x and 60x faster than mypy and Pyright" uncached on home-assistant; PyTorch editor recheck 4.7 ms vs Pyright 386 ms, Pyrefly 2.38 s — Marsh, 2025-12-16, https://astral.sh/blog/ty (chart vs text differ slightly: 370.5 ms, 2.60 s)
- Polars: PDS-H SF-10, c7a.24xlarge, Polars streaming 3.89 s vs pandas 2.2.3 365.71 s (~94x) — Ritchie Vink, 2025-06-01, https://pola.rs/posts/benchmarks/ (vendor; pandas single-threaded)
- pydantic-core: no primary 5–50x claim found; docs say ">300% faster than dedicated code" — https://pydantic.dev/docs/validation/latest/get-started/why/ — do NOT use 5–50x
- fish 4.0: ~57K C++ → ~75K Rust; speed "usually slightly better", memory higher baseline / lower peak; ~2 years, mostly 7 people; lost Cygwin; "The killer feature… is Send and Sync" — 2024-12-28, https://fishshell.com/blog/rustport/
- TypeScript → Go: ~10x (VS Code 77.8 s → 7.5 s), ~half memory — Anders Hejlsberg, 2025-03-11, https://devblogs.microsoft.com/typescript/typescript-native-port/ ; "Why Go" (Ryan Cavanaugh, 2025-03-05) never mentions Rust: "a port that maintains the existing behavior", "Idiomatic Go strongly resembles the existing coding patterns", "the downsides of a GC aren't particularly salient in our codebase" — https://github.com/microsoft/typescript-go/discussions/411
- Ubuntu 25.10 sudo-rs + uutils: memory safety "at the privilege boundary", no perf claims — jnsgruk, 2025-05-06, https://discourse.ubuntu.com/t/adopting-sudo-rs-by-default-in-ubuntu-25-10/60583

## Reversed / criticised
- Prisma Rust → TypeScript query engine: up to 3.4x faster, bundle 14 MB → 1.6 MB; cites cross-language serialization, deployment, community contribution difficulty — Nikolas Burk, 2025-07-24, https://www.prisma.io/blog/prisma-orm-without-rust-latest-performance-benchmarks (findUnique 19 → 25 ms slower; win from removing boundary)
- Rust compiler performance survey (3,700+): ~45% of those who stopped using Rust cite compile times; 55% wait >10 s for rebuild — Jakub Beránek, 2025-09-10, https://blog.rust-lang.org/2025/09/10/rust-compiler-performance-survey-2025-results/
- uutils `date -r` bug broke unattended upgrades, Ubuntu 25.10 — juliank, 2025-10-23, https://discourse.ubuntu.com/t/enabling-updates-on-ubuntu-25-10-systems/70773
- LogLog Games "Leaving Rust gamedev after 3 years": "the borrow checker forces a refactor at the most inconvenient times" — 2024-04-26, https://loglog.games/blog/leaving-rust-gamedev/

## LLM evaluations across languages
- Multi-SWE-bench: Rust best 15.90% (239 tasks) vs Python 52.20% (500), Claude 3.7 Sonnet + MopenHands — ByteDance, 2025-04-03, https://arxiv.org/html/2504.02605 (different task sets)
- SWE-bench Multilingual: Rust best language 58.14% (25/43), overall 42.67%, Claude 3.7 Sonnet + SWE-agent — https://www.swebench.com/multilingual.html (no Python). Disagrees with Multi-SWE-bench on Rust.
- Rust-SWE-bench (500 tasks): ReAct up to 21.2%, RustForger + Claude 3.7 Sonnet 28.6% — Xiang et al., ICSE 2026, https://arxiv.org/abs/2602.22764
- CRUST-Bench (C → safe Rust, 100): o3 19 single-shot, 31 after 3 rounds compiler repair, 48 after test repair — Khatry et al., COLM 2025, https://arxiv.org/html/2504.15254v3 (internal inconsistencies)
- Type-constrained decoding (TypeScript): "94% of compilation errors result from failing type checks"; −75.3% compile errors HumanEval, −52.1% MBPP — Mündler, He et al., 2025-05-08, https://arxiv.org/abs/2504.09246
- Compiler-in-loop for C, 16 models: compile success +5.3 to +79.4 points — Kjellberg et al., 2026-01-17, https://arxiv.org/abs/2601.12146
- Aider polyglot: 225 tasks, 34 Python, 30 Rust, no per-language scores — https://aider.chat/2024/12/21/polyglot.html

## Essays
- Armin Ronacher recommends Go: "Agents struggle with Python's magic"; Rust agents "misunderstand cargo test's invocation syntax" — 2025-06-12, https://lucumr.pocoo.org/2025/6/12/agentic-coding/
- Daniel Szoke (Sentry): "A compiler error is actionable feedback, not merely a failed generation" — AI Engineer Europe, Apr 2026, https://www.ai.engineer/talks/ugUeZ8-b-u0-why-rust-is-ideal-language-vibe-coding
- Cassidy Williams (GitHub): type systems as AI safety net; cites 94% — 2026-01-08, https://blog.github.com/ai-and-ml/llms/why-ai-is-pushing-developers-toward-typed-languages/
- Hejlsberg: "AI's ability to write code in a language is proportional to how much of that language it's seen" — 2025-11-06, https://blog.github.com/developer-skills/programming-languages-and-frameworks/typescripts-rise-in-the-ai-era-insights-from-lead-architect-anders-hejlsberg/

## Popularity
- Octoverse 2025: TypeScript #1 (Aug 2025), 2,636,006 monthly contributors, ~42k ahead of Python; Python +48.78%, leads AI repos (582,196) — 2025-10-28
- Octoverse 2026: TypeScript #1, Python #2; Rust +162% YoY (fastest of top languages); TS primary in 35% of new repos with agent signal vs 24% without — 2026-10-28, https://blog.github.com/news-insights/octoverse/octoverse-commits-pushes-reach-new-highs-in-2026-as-developers-build-with-agents/
- Stack Overflow 2025: Rust most admired 72%; Python usage 57.9% (+7); Rust usage 14.8% — https://survey.stackoverflow.co/2025/technology
- Stack Overflow 2026 (2026-10-06): JS 62%, Python 58%, Rust 12th by usage; Claude Code used by 66% of agent users — https://stackoverflow.blog/2026/10/06/the-results-of-the-2026-developer-survey-are-here/

Dropped (no primary source): Galen Hunt Microsoft C/C++ 2030 post, Hector Martin resignation, pydantic 5–50x.
