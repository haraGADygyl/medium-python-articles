"""Phase 6 (blocks, loops, block scopes, set): visible examples and hidden cases, by hand."""

from pathlib import Path

from casekit import Bucket, eol, err

ROOT = Path(__file__).resolve().parents[1]
EX, HID = Bucket(), Bucket()


def prog(*lines: str) -> str:
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- examples
p = prog('let seen = {}', 'for w in ["fig", "apple", "fig"] do', '  if has(seen, w) then',
         '    set seen[w] = seen[w] + 1', '  else', '    set seen[w] = 1', '  end', 'end',
         'let n = 0', 'while 1 do', '  set n = n + 1', '  if n == 3 then', '    break', '  end',
         'end', 'print seen, n', 'set total = n')
EX.bad("readme-loops", "loops", p, '{"fig": 2, "apple": 1} 3\n', err(p, 17, "total"))
p = prog("let i = 0", "let total = 0", "while i < 5 do", "  set total = total + i",
         "  set i = i + 1", "end", "print total, i")
EX.ok("while-sum", "loops", p, "10 5\n")
p = prog('for x in [1, "b"] do', "  print x", "end", 'for c in "hé" do', "  print c", "end",
         'for k in {"x": 1, 2: 0} do', "  print k", "end")
EX.ok("for-over-each-kind", "loops", p, "1\nb\nh\né\nx\n2\n")
p = prog("let n = 7", "if n % 2 == 0 then", '  print "even"', "else", '  print "odd"', "end")
EX.ok("if-else-block", "blocks", p, "odd\n")
p = prog("let a = [1, 2]", "set a[-1] = 5", 'let d = {"k": 1}', 'set d["j"] = 2', "print a, d")
EX.ok("set-element", "set", p, '[1, 5] {"k": 1, "j": 2}\n')
p = prog("print 1", "while 1 do", "  print 2")
EX.bad("unclosed-block", "block-syntax", p, "", err(p, 2, "while"))
p = prog("if 1 then", "  break", "end")
EX.bad("break-outside-loop", "block-syntax", p, "", err(p, 2, "break"))

# ---------------------------------------------------------------- hidden: if blocks
p = prog("if 0 then", "  print 1", "end", "print 2")
HID.ok("if-false-without-else", "blocks", p, "2\n")
p = prog("let x = 5", "if x > 3 then", "  if x > 4 then", '    print "big"', "  else",
         '    print "medium"', "  end", "else", '  print "small"', "end")
HID.ok("nested-if-else", "blocks", p, "big\n")
p = prog('if "x" then', "  print 1", "end")
HID.bad("if-block-condition-type", "blocks", p, "", err(p, 1, "if"))
p = prog("if 1 then print 2")
HID.bad("if-statement-ends-after-then", "block-syntax", p, "", err(p, 1, "print"))
p = prog("if 1 then # comment", "  print 1 # comment", "end # done")
HID.ok("block-lines-with-comments", "blocks", p, "1\n")
# ---------------------------------------------------------------- hidden: loops
p = prog("while 0 do", "  print 1 / 0", "end", 'print "done"')
HID.ok("while-false-never-runs", "loops", p, "done\n")
p = prog("let x = [1]", "while x do", "end")
HID.bad("while-condition-type", "loops", p, "", err(p, 2, "while"))
p = prog("let i = 0", "while i < 10 do", "  set i = i + 1", "  if i % 3 == 0 then",
         "    continue", "  end", "  if i > 7 then", "    break", "  end", "  print i", "end",
         'print "i=" + str(i)')
HID.ok("break-and-continue", "loops", p, "1\n2\n4\n5\n7\ni=8\n")
p = prog("for a in [1, 2, 3] do", "  for b in [10, 20, 30] do", "    if b == 20 then",
         "      break", "    end", "    print a * b", "  end", "end")
HID.ok("break-leaves-inner-loop-only", "loops", p, "10\n20\n30\n")
p = prog("for x in range(0, 6) do", "  if x % 2 then", "    continue", "  end", "  print x", "end")
HID.ok("continue-in-for", "loops", p, "0\n2\n4\n")
p = prog("let xs = [1, 2, 3]", "for x in xs do", "  set xs = push(xs, x)", "end", "print xs")
HID.ok("for-goes-through-snapshot", "loops", p, "[1, 2, 3, 1, 2, 3]\n")
p = prog('let d = {"a": 1}', "for k in d do", '  set d["b"] = 2', '  set d = put(d, k + "!", 0)',
         "end", "print d")
HID.ok("for-over-dictionary-snapshot", "loops", p, '{"a": 1, "b": 2, "a!": 0}\n')
p = prog("print 0", "for x in 5 do", "end")
HID.bad("for-value-type", "loops", p, "0\n", err(p, 2, "for"))
p = prog("for x in [] do", "  print 1 / 0", "end", 'print "ok"')
HID.ok("for-over-empty", "loops", p, "ok\n")
p = prog("for i in [2, 1, 0] do", "  print 10 / i", "end")
HID.bad("error-inside-loop-keeps-output", "loops", p, "5\n10\n", err(p, 2, "/"))
p = prog("let i = 0", "let total = 0", "while i < 50000 do", "  set total = (total + i * i) % 1000003",
         "  set i = i + 1", "end", "print total")
HID.ok("long-loop", "loops", p, f"{sum(i * i for i in range(50000)) % 1000003}\n")
# ---------------------------------------------------------------- hidden: scopes
p = prog("for x in [1] do", "end", "print x")
HID.bad("for-variable-gone-after-loop", "scopes", p, "", err(p, 3, "x"))
p = prog("let x = 100", "for x in [1, 2] do", "  print x", "end", "print x")
HID.ok("for-variable-hides-global", "scopes", p, "1\n2\n100\n")
p = prog("let x = 1", "if 1 then", "  let x = 2", "  print x", "end", "print x")
HID.ok("let-in-block-is-local", "scopes", p, "2\n1\n")
p = prog("let x = 1", "if 1 then", "  set x = 2", "end", "print x")
HID.ok("set-updates-global", "scopes", p, "2\n")
p = prog("let x = 1", "if 1 then", "  let x = 10", "  set x = 20", "  print x", "end", "print x")
HID.ok("set-targets-innermost", "scopes", p, "20\n1\n")
p = prog("if 1 then", "  let y = 5", "  if 1 then", "    set y = y + 1", "    print y", "  end",
         "  print y", "end")
HID.ok("block-local-seen-by-nested-block", "scopes", p, "6\n6\n")
p = prog("if 1 then", "  let z = 1", "end", "print z")
HID.bad("block-local-gone-after-block", "scopes", p, "", err(p, 4, "z"))
p = prog("for i in [1, 2] do", "  if i == 2 then", "    print t", "  end", "  let t = i", "end")
HID.bad("fresh-scope-each-round", "scopes", p, "", err(p, 3, "t", 2))
p = prog("fn show() = v", "if 1 then", "  let v = 3", "  print show()", "end")
HID.bad("named-function-ignores-block-locals", "scopes", p, "", err(p, 1, "v"))
p = prog("let count = 0", "fn get() = count", "for i in range(0, 3) do", "  set count = count + 1",
         "end", "print get()")
HID.ok("named-function-sees-set-global", "scopes", p, "3\n")
p = prog("let fs = []", "for n in range(0, 3) do", "  let sq = n * n", "  set fs = push(fs, fn() => sq)",
         "  set sq = 100", "end", "print map(fn(f) => f(), fs)")
HID.ok("closure-captures-block-value", "scopes", p, "[0, 1, 4]\n")
p = prog("let g = 1", "let f = fn() => g", "set g = 2", "print f()")
HID.ok("closure-reads-set-global", "scopes", p, "2\n")
# ---------------------------------------------------------------- hidden: set
p = prog("print 1", "set nope = 1")
HID.bad("set-undefined", "set", p, "1\n", err(p, 2, "nope"))
p = prog("set nope = 1 / 0")
HID.bad("set-looks-up-name-first", "set", p, "", err(p, 1, "nope"))
p = prog("fn f() = 1", "set f = 5", "print f")
HID.ok("set-any-kind", "set", p, "5\n")
p = prog("let a = [1, 2]", "let b = a", "set a[0] = 9", "print a, b")
HID.ok("set-element-copies-list", "set", p, "[9, 2] [1, 2]\n")
p = prog('let d = {"k": [1]}', "let e = d", 'set d["k"] = []', "print e, d")
HID.ok("set-element-copies-dictionary", "set", p, '{"k": [1]} {"k": []}\n')
p = prog("let a = [1, 2, 3]", "set a[-3] = 0", "print a", "set a[3] = 1")
HID.bad("set-element-out-of-range", "set", p, "[0, 2, 3]\n", err(p, 4, "["))
p = prog('let d = {"a": 1, "b": 2}', 'set d["a"] = 3', 'set d[1] = "x"', "print d")
HID.ok("set-dictionary-key-position", "set", p, '{"a": 3, "b": 2, 1: "x"}\n')
p = prog('let s = "abc"', 'set s[0] = "x"')
HID.bad("set-element-of-string", "set", p, "", err(p, 2, "["))
p = prog("let a = [1]", "set a[ghost] = 1 / 0")
HID.bad("set-index-before-value", "set", p, "", err(p, 2, "ghost"))
p = prog("let a = [[1]]", "print 1", "set a[0][0] = 2")
HID.bad("set-one-level-only", "block-syntax", p, "", err(p, 3, "[", 2))
p = prog("set abs = 1")
HID.bad("set-built-in", "block-syntax", p, "", err(p, 1, "abs"))
# ---------------------------------------------------------------- hidden: block syntax
p = prog("while 0 do", "else", "end")
HID.bad("else-outside-if", "block-syntax", p, "", err(p, 2, "else"))
p = prog("if 1 then", "else", "else", "end")
HID.bad("second-else", "block-syntax", p, "", err(p, 3, "else"))
p = prog("print 1", "end")
HID.bad("end-without-block", "block-syntax", p, "", err(p, 2, "end"))
p = prog("if 1 then", "  fn f() = 1", "end")
HID.bad("fn-inside-block", "block-syntax", p, "", err(p, 2, "fn"))
p = prog("print 1", "continue")
HID.bad("continue-outside-loop", "block-syntax", p, "", err(p, 2, "continue"))
p = prog("while 1 do", "  if 1 then", "  print 1")
HID.bad("innermost-unclosed-block", "block-syntax", p, "", err(p, 2, "if"))
p = prog("while 1 do", "  print (")
HID.bad("line-error-before-unclosed", "block-syntax", p, "", eol(p, 2))
p = prog("if 1 then", "else 1", "end")
HID.bad("else-stands-alone", "block-syntax", p, "", err(p, 2, "1"))
p = prog("let end = 1")
HID.bad("new-keywords-not-names", "block-syntax", p, "", err(p, 1, "end"))
# ---------------------------------------------------------------- hidden: robustness
p = "if 1 then\r\n  print 1\r\nend\r\n"
HID.ok("blocks-with-crlf", "robustness", p, "1\n")
p = "".join(f"{' ' * i}if 1 then\n" for i in range(200)) + "print 7\n" + "end\n" * 200
HID.ok("deeply-nested-blocks", "robustness", p, "7\n")

DROP = {"block-lines-with-comments", "set-any-kind", "for-over-empty", "else-stands-alone",
        "set-looks-up-name-first"}
HID.cases = [c for c in HID.cases if c["name"] not in DROP]

if __name__ == "__main__":
    EX.write(ROOT / "spec6" / "examples")
    HID.write(ROOT / "cases" / "phase6")
    print(f"phase6: {len(EX.cases)} examples, {len(HID.cases)} hidden")
