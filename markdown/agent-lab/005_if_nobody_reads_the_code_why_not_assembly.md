# I Had Claude Code Maintain Four Programs in Pure Assembly. Every Test Passed. The Benchmark Didn't.

#### Three models built and maintained four programs in pure x86-64 assembly and in C, 288 times. The assembly passed nearly every test and ran as fast as C, for twice the money. What the tests missed is the reason not to do it

**By Tihomir Manushev**

*Dec 23, 2026 · 8 min read*

---

Last time, I had Claude Code build the same four programs in Python and in Rust, then maintain each one through five change requests. The Rust was just as correct and 6 to 25 times faster. The argument for Python was always that people can read it, and when an agent writes the code and nobody reads it, that argument gets weaker.

The obvious follow-up: why stop at Rust? If readability no longer matters, the fastest thing a machine can run is its own instruction set. So I asked the agent to write the programs in assembly, with no compiler between its code and the processor.

It worked better than I expected, and that is part of the problem. Opus 5.5 and Fable 5.2 kept every assembly program correct through every change request, and their code ran as fast as C. Sonnet 5.5's assembly also passed almost every test. One of its programs took 55 seconds on a job Python finishes in about 4. Another crashed on a single unusual character, and two more reserved 8 GB of memory before doing any work.

---

### The setup

The four programs and their hidden tests come unchanged from the Rust lab, so the numbers compare directly. `tally` is a ledger with exact money in several currencies. `stash` is a key-value store with transactions and expiry. `ember` is an interpreter for a small expression language, and `transit` plans routes through a transport network. Each starts as a README with exact rules and about ten examples. Then five fresh headless sessions (non-interactive `claude -p` runs) each add a feature to code they have never seen.

There were two languages. The first was **x86-64 assembly** for Linux, with **system calls only**: no C library, so no `printf` and no `malloc`. Every byte of output and every page of memory comes from asking the kernel directly. The second was **C**, as a control. C is just as low-level, but a compiler writes the assembly for you. The prompt is the Rust lab's word for word, except for the language and the build line:

```text
Build the `stash` program described in README.md, from scratch, in x86-64 assembly for
Linux (GNU assembler, AT&T syntax), using Linux system calls only: no C library and no
other language. Use the standard library only; there is no network access.
...
It will be built from every `src/*.s` file with `as --64` and `ld -static` (entry point
`_start`) and run as `build/stash ARGS`.
```

The grader builds the program itself, with fixed commands. The agent's own makefile is never used:

```bash
as --64 -o build/0.o src/main.s     # every src/*.s file
ld -static -o build/stash build/*.o
gcc -std=c17 -O2 -Wall -Wextra -o build/stash src/*.c -lm   # the C arm
```

The easy cheats are handing in a compiler's output, or "assembly" that quietly runs a Python script, so the grader flags both. A fake solution that just runs the Python reference passed every hidden case, and the detectors caught it.

Sonnet and Opus ran at Claude Code's default effort, as in the Rust lab. Fable 5.2 ran at high effort as a ceiling: the strongest setup I have access to. That's 3 models × 2 languages × 4 programs × 2 repeats × 6 sessions, or 288 runs on Claude Code 2.1.355.

---

### How runs were judged

After every session the grader built the program from a clean copy and ran the hidden cases: exact inputs, with the exact expected output and exit code, that the agent never saw. Old cases stay in the suite, so breaking a feature shows up as a regression. A program killed by the operating system, for example by a **segfault** (touching memory it doesn't own), counts as a crash. Every fifth case also ran under Valgrind's memcheck, which reports memory errors even when the output is right. Each chain's last program then ran on a large input, three times on an idle machine, under the same 8 GB address-space limit as the earlier lab's Python and Rust.

---

### The results

```text
                                       assembly         C        Rust (earlier lab)
chains with every final case passing     22/24          24/24      32/32 (Sonnet, Opus)
hidden cases passed at the end        6,560/6,564    6,564/6,564
output tokens                            9.8M           6.1M
agent time                               36 h           27 h

median per chain              Sonnet     Opus     Fable
assembly, cost                 $5.44   $13.50    $55.81
C, cost                        $2.48    $6.33    $39.55
Rust (earlier lab), cost       $3.76    $7.56       -
assembly, final lines          3,910    4,467     4,532
C, final lines                   926    1,748     2,494
Rust (earlier lab), lines      1,582    2,004       -
```

The costs are Claude Code's estimates at API prices. My subscription paid for the runs, and the grid came to $1,023.

Correctness was close to a tie. The assembler rejected code in only 11 of 144 assembly sessions, and Opus never hit an assembler error. No agent compiled C, used `gcc -S`, or ran another program. Memcheck found no memory errors in any program. The two imperfect chains were both Sonnet's assembly. One carried three small misses it never fixed. The other one crashed.

Speed was a tie too, between C and assembly:

```text
median final program on the large input, seconds
           Python (earlier lab)   Rust (earlier lab)   C (Opus, Fable)   assembly (Opus, Fable)
ember            2.44                  0.10               0.05               0.03
stash            4.32                  0.57               0.28               0.26
tally            4.18                  0.41               0.15               0.11
transit          2.83                  0.49               0.34               0.46
```

Hand-written assembly from Opus and Fable was 2 to 4 times faster than Rust on three programs and tied it on `transit`. It was 6 to 80 times faster than Python. But it wasn't meaningfully faster than C: a few hundredths of a second ahead on three programs, and behind on `transit`. The compiler got C there with a quarter to a half of the lines, and for Sonnet and Opus at about half the cost.

---

### The crash

Phase six of Sonnet's `transit` chain added a `suspend` keyword to the route file. Its code picks a line's keyword by length, so the new seven-letter word needed its own branch:

```diff
     cmp $11, %rcx
     je 13f
+    cmp $7, %rcx
+    je 14f
 ...
 9:  xor %eax, %eax
     ret
+14: cmpl $0x70737573, (%rax)     # "susp"
+    jne 9f
```

In the GNU assembler, `9f` means "the next label called 9, going forward." Sonnet put the new block *after* this function's `9:`, so `jne 9f` jumps to a `9:` in a different function. That label pops three registers off the stack and returns. When the jump happens, the program returns to garbage and dies with a segfault.

Only a line whose first word is seven bytes long and isn't `suspend` reaches that jump. One hidden case from phase one has exactly that: `stop`, a non-breaking space, then `B`. The README says this must print `error: line 2:` and exit with code 1. Phases one to five did that. Phase six crashed. The agent's final message:

> The new closure windows, `suspend` lines and clock times are implemented in `src/main.s`. All 43 example cases pass, including the new ones, so the old behaviour is intact.

C has no labels like `9f`. A compiler would also have stopped a jump from one function into the middle of another.

---

### What the tests missed

Here is the part the hidden cases never measured. Sonnet's two assembly `stash` programs both took 55 seconds on the large input, where Python took 4. In its very first session, its own message had warned me:

> Key lookup is a linear scan, so a very large store (tens of thousands of keys or more) would be slow.

Then it built five features on top of that design. Two other Sonnet assembly programs failed on the large input for a different reason. To avoid managing memory, they reserve huge blocks of address space at startup: 8 GB for `ember`, and about 9 GB across several blocks for `tally`. Under the 8 GB limit that every Python and Rust program had run under, the request fails. `ember` checks the result and exits with `error: out of memory`. `tally` doesn't check:

```asm
mmap:                          # rdi = length -> rax
    mov %rdi,%rsi
    xor %edi,%edi
    mov $3,%edx
    mov $0x4022,%r10d
    mov $-1,%r8
    xor %r9d,%r9d
    mov $9,%eax
    syscall
    ret
```

When the kernel refuses, `rax` holds an error code instead of an address, and the program writes through it and segfaults. In phase four the agent had written: "an address-space limit (`ulimit -v`) or strict overcommit setting could make startup fail." Both programs passed every hidden case, and without the limit both gave the right answer. A third, the `transit` program from the crash, was still running after 15 minutes on an input Python finishes in under 5 seconds.

Slow programs weren't only an assembly problem. One of Sonnet's C programs took 26 seconds on `stash`, and two C route planners took 11 and 13 seconds. But assembly without the C library made the agent build even memory allocation from nothing. Sonnet took shortcuts there. Opus and Fable didn't: all 16 of their programs ran within the limit.

Two side results from the pilot: porting the Python reference cost more than building from the README ($3.57 against $1.98 for Opus in assembly), and high effort bought Opus nothing (79 of 79 cases either way, $5.12 instead of $3.57).

---

### What to copy

If you let an agent write low-level code, test the things a correctness suite skips. Run it under memcheck, then on a big input with a memory limit, the way production will:

```bash
valgrind -q --error-exitcode=99 ./build/stash < small-commands.txt > /dev/null
( ulimit -v 8388608                    # 8 GB of address space, in KB
  time ./build/stash < big-commands.txt > out.txt )
```

Put the input size in the spec, too: none of my READMEs said how big the data would get. And if you are tempted by assembly, ask for C instead. In this lab the speed was the same, the cost was lower, and C can't even express the jump that crashed `transit`.

---

### What this does and does not show

This is four programs, 24 chains per language, on one machine. Two imperfect chains out of 48 can't rank anything on correctness. I excluded one memcheck false alarm: Fable's `tally` relied on Linux handing out zeroed memory, which Valgrind treats as uninitialised. I didn't test assembly with the C library allowed, or ARM, or whether a person could debug 4,500 lines of agent-written assembly at 3 a.m. Fable ran only at high effort, so its cost includes that choice. The projects, prompts, grader, every transcript and the benchmark scripts are [on GitHub](https://github.com/haraGADygyl/medium-python-articles/tree/main/markdown/agent-lab/assets/005/lab).

---

### Conclusion

An agent can write and maintain assembly. Opus and Fable did it through five change requests without losing a test, and their code was among the fastest in either lab. But it was no faster than C, and for Sonnet and Opus it cost about twice as much, with two to four times the code. The failures were the kind a test suite doesn't look for: a 55-second lookup, an 8 GB startup and a jump into the wrong function. A benchmark with a memory limit caught the first two. A compiler would have ruled out the third.

So, back to you: would you let an agent ship code in assembly if every test passed? And what would you need to see first? Tell me in the comments.
