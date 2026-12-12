"""Phase 5 (dictionaries; CHANGED: quoted strings inside containers, strict ==): cases by hand."""

from pathlib import Path

from casekit import Bucket, eol, err

ROOT = Path(__file__).resolve().parents[1]
EX, HID = Bucket(), Bucket()

# Earlier cases that no longer hold; each has a replacement below (marked "replaces").
SUPERSEDES = [
    "phase2/mixed-equality",
    "phase3/strings-raw-in-lists",
    "phase3/element-expressions",
    "phase3/str-of-list",
    "phase3/mixed-kind-list-equality",
    "phase4/sort-is-stable",
]
REMOVE_EXAMPLES = ["002-string-comparisons.json", "001-readme-lists.json", "006-list-equality.json"]

# ---------------------------------------------------------------- examples
p = ('let stock = {"apple": 3, "fig": 0}\nlet more = put(stock, "pear", 5)\n'
     'print more, keys(more), stock["apple"]\nprint len(stock), stock == more, has(more, "pear")\n'
     'print stock["kiwi"]\n')
EX.bad("readme-dictionaries", "dictionaries", p,
       '{"apple": 3, "fig": 0, "pear": 5} ["apple", "fig", "pear"] 3\n2 0 1\n', err(p, 5, "["))
p = 'let xs = [3, "four", [5]]\nprint xs, len(xs), xs[-1][0], push(slice(xs, 0, 1), 6)\nprint xs[3]\n'
EX.bad("readme-lists-quoted", "display", p, '[3, "four", [5]] 3 5 [3, 6]\n', err(p, 3, "["))
p = 'print "abc" < "abd", "ab" < "abc", "a" == "a", "x" != "y"\nprint 1 == "1"\n'
EX.bad("strict-string-comparisons", "equality", p, "1 1 1 1\n", err(p, 2, "=="))
p = 'print [1, [2]] == [1, [2]], [1] != [1, 1], [1, "a"] == [2, 3]\nprint [] == ""\n'
EX.bad("strict-list-equality", "equality", p, "1 1 0\n", err(p, 2, "=="))
p = 'print ["a", "b c"], "plain", str(["q"]) + "!"\n'
EX.ok("quoted-inside-lists", "display", p, '["a", "b c"] plain ["q"]!\n')
p = 'let d = {"b": 1, "a": [2]}\nprint d, d["a"], len(d), values(d), has(d, "c")\n'
EX.ok("dictionary-basics", "dictionaries", p, '{"b": 1, "a": [2]} [2] 2 [1, [2]] 0\n')

# ---------------------------------------------------------------- hidden: replacements
p = 'print 1 == 1, "a" != "b"\nprint 1 == "1"\n'
HID.bad("mixed-equality-is-type-error", "equality", p, "1 1\n", err(p, 2, "=="))  # replaces
p = 'print "" != 0\n'
HID.bad("mixed-inequality-is-type-error", "equality", p, "", err(p, 1, "!="))
p = 'print ["a", "b c", ""], ["x\\ty"]\n'
HID.ok("strings-quoted-in-lists", "display", p, '["a", "b c", ""] ["x\\ty"]\n')  # replaces
p = 'let n = 3\nprint [n, n * n, -n, "n" * n]\n'
HID.ok("element-expressions-quoted", "display", p, '[3, 9, -3, "nnn"]\n')  # replaces
p = 'print len(str([1, [2, "ab"]])), str([]) + "!"\n'
HID.ok("str-of-list-quoted", "display", p, "14 []!\n")  # replaces
p = 'print [1] == [1], [[1]] != [[2]]\nprint [[1]] != [["1"]]\n'
HID.bad("mixed-kinds-inside-lists", "equality", p, "1 1\n", err(p, 2, "!="))  # replaces
p = 'print sort([[1, 9], [0, 8], [1, 1], [0, 2]], fn(p) => p[0]), sort(["b", "", "a"]), sort([])\n'
HID.ok("sort-is-stable-quoted", "display", p, '[[0, 8], [0, 2], [1, 9], [1, 1]] ["", "a", "b"] []\n')  # replaces
# ---------------------------------------------------------------- hidden: display
p = 'print ["say \\"hi\\"", "back\\\\slash", "line\\nbreak"]\n'
HID.ok("escapes-in-display", "display", p, '["say \\"hi\\"", "back\\\\slash", "line\\nbreak"]\n')
p = 'print "a\\"b", str("x") + "!", "t\\tab"\n'
HID.ok("strings-alone-unquoted", "display", p, 'a"b x! t\tab\n')
p = 'print [["a"], [[""]]], str(["é😀"])\n'
HID.ok("nested-quoting", "display", p, '[["a"], [[""]]] ["é😀"]\n')
p = 'print "list: " + str([1, "two"]), len(str(["a\\nb"]))\n'
HID.ok("str-of-list-with-escapes", "display", p, 'list: [1, "two"] 8\n')
p = 'print [abs, "abs", fn(x) => x]\n'
HID.ok("functions-unquoted", "display", p, '[<fn abs>, "abs", <fn>]\n')
# ---------------------------------------------------------------- hidden: strict equality
p = 'print 1 == 1, "a" == "a", [1, "a"] == [1, "a"], {} == {}, {"a": 1} == {"a": 1}\n'
HID.ok("same-kind-equality", "equality", p, "1 1 1 1 1\n")
p = "print [] == 0\n"
HID.bad("list-versus-integer", "equality", p, "", err(p, 1, "=="))
p = 'print [1, "a"] == [2, 3], [1, 2] == [1, 2, "x"]\nprint [1, "a"] == [1, 3]\n'
HID.bad("comparison-stops-at-first-difference", "equality", p, "0 0\n", err(p, 2, "=="))
p = 'print "x" == 1 / 0\n'
HID.bad("operands-before-kind-check", "equality", p, "", err(p, 1, "/"))
p = 'print if 1 == "1" then 1 else 0\n'
HID.bad("mixed-equality-in-condition", "equality", p, "", err(p, 1, "=="))
p = 'print filter(fn(x) => x == 1, [1, 2])\nprint filter(fn(x) => x == 1, [1, "1"])\n'
HID.bad("mixed-equality-in-callback", "equality", p, "[1]\n", err(p, 2, "=="))
# ---------------------------------------------------------------- hidden: dictionaries
p = 'print {}, {1: "one", "1": 1}, {"k": [1, {"n": {}}]}\n'
HID.ok("dictionary-display", "dictionaries", p, '{} {1: "one", "1": 1} {"k": [1, {"n": {}}]}\n')
p = 'print {"a": 1, "b": 2, "a": 3}\n'
HID.ok("duplicate-key-keeps-first-position", "dictionaries", p, '{"a": 3, "b": 2}\n')
p = 'let d = {"x": 10, 2: 20}\nprint d["x"], d[2], {1: "a"}[1]\n'
HID.ok("dictionary-indexing", "dictionaries", p, "10 20 a\n")
p = 'let d = {"x": 1}\nprint d["x"]\nprint d["y"]\n'
HID.bad("key-not-found", "dictionaries", p, "1\n", err(p, 3, "["))
p = 'let d = {1: "int"}\nprint has(d, 1), has(d, "1")\nprint d["1"]\n'
HID.bad("integer-and-string-keys-differ", "dictionaries", p, "1 0\n", err(p, 3, "["))
p = 'let d = {0: "a"}\nprint d[0]\nprint d[-1]\n'
HID.bad("negative-key-is-ordinary", "dictionaries", p, "a\n", err(p, 3, "["))
p = "print {[1]: 2}\n"
HID.bad("list-as-literal-key", "dictionaries", p, "", err(p, 1, ":"))
p = "print {abs: 1 / 0}\n"
HID.bad("key-checked-before-value", "dictionaries", p, "", err(p, 1, ":"))
p = 'print {"a": 1}[[1]]\n'
HID.bad("list-as-index-key", "dictionaries", p, "", err(p, 1, "[", 1))
p = 'let d = {"z": 1, "a": 2, "m": 3}\nprint keys(d), values(d), items(d), d\n'
HID.ok("insertion-order", "dictionaries", p,
       '["z", "a", "m"] [1, 2, 3] [["z", 1], ["a", 2], ["m", 3]] {"z": 1, "a": 2, "m": 3}\n')
p = 'let d = {"a": 1, "b": 2}\nprint put(d, "a", 9), put(d, "c", 3), d\n'
HID.ok("put-keeps-position", "dictionaries", p,
       '{"a": 9, "b": 2} {"a": 1, "b": 2, "c": 3} {"a": 1, "b": 2}\n')
p = 'let d = {"a": 1, "b": 2}\nprint remove(d, "a"), put(remove(d, "a"), "a", 1), remove(d, "zz")\n'
HID.ok("remove-then-put-goes-last", "dictionaries", p,
       '{"b": 2} {"b": 2, "a": 1} {"a": 1, "b": 2}\n')
p = 'print {"a": 1, "b": 2} == {"b": 2, "a": 1}, {"a": 1} == {"a": 2}, {"a": 1} == {"b": 1}, {1: 1} != {"1": 1}\n'
HID.ok("dictionary-equality", "dictionaries", p, "1 0 0 1\n")
p = 'print {"a": 1, "b": "x"} == {"a": 2, "b": 3}\nprint {"b": "x", "a": 1} == {"a": 1, "b": 3}\n'
HID.bad("dictionary-values-in-left-order", "dictionaries", p, "0\n", err(p, 2, "=="))
p = 'print len({}), len({1: 2, 3: 4}), str({"k": "v"})\n'
HID.ok("len-and-str-of-dictionary", "dictionaries", p, '0 2 {"k": "v"}\n')
p = "print {} + {}\n"
HID.bad("dictionary-plus", "dictionaries", p, "", err(p, 1, "+"))
p = "print 1\nprint not {}\n"
HID.bad("dictionary-as-condition", "dictionaries", p, "1\n", err(p, 2, "not"))
p = "print has({}, [1])\n"
HID.bad("has-needs-key", "dictionaries", p, "", err(p, 1, "has"))
p = "print put([1], 0, 2)\n"
HID.bad("put-needs-dictionary", "dictionaries", p, "", err(p, 1, "put"))
p = "print sort([{}, {}])\n"
HID.bad("sort-dictionaries", "dictionaries", p, "", err(p, 1, "sort"))
p = 'let d = {"a": 1, "b": 2}\nprint map(fn(k) => d[k] * 10, keys(d))\n'
HID.ok("map-over-keys", "dictionaries", p, "[10, 20]\n")
p = 'let d = {"m": {"n": [5, 6]}}\nprint d["m"]["n"][-1]\n'
HID.ok("nested-dictionary-index", "dictionaries", p, "6\n")
p = 'print {"a" 1}\n'
HID.bad("dictionary-missing-colon", "syntax", p, "", err(p, 1, "1"))
p = 'print {"a": 1,}\n'
HID.bad("dictionary-trailing-comma", "syntax", p, "", err(p, 1, "}"))
p = "print {1: 2\n"
HID.bad("dictionary-unclosed", "syntax", p, "", eol(p, 1))
p = "let keys = 1\n"
HID.bad("dictionary-names-reserved", "syntax", p, "", err(p, 1, "keys"))

DROP = {"dictionary-plus", "list-versus-integer"}
HID.cases = [c for c in HID.cases if c["name"] not in DROP]

if __name__ == "__main__":
    EX.write(ROOT / "spec5" / "examples")
    (ROOT / "spec5" / "REMOVE_EXAMPLES.txt").write_text("\n".join(REMOVE_EXAMPLES) + "\n")
    HID.write(ROOT / "cases" / "phase5", SUPERSEDES)
    print(f"phase5: {len(EX.cases)} examples, {len(HID.cases)} hidden")
