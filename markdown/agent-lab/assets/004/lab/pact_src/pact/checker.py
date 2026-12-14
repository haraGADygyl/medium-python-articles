"""The static half: import rules and effects, read from the source without running it."""

import ast
import sys
from dataclasses import dataclass, field
from pathlib import Path

from pact.syntax import parse

CACHES = {"cache", "lru_cache", "cached_property"}
BUILTIN_EFFECTS = {
    "datetime.date.today": "clock", "datetime.datetime.now": "clock",
    "datetime.datetime.today": "clock", "datetime.datetime.utcnow": "clock",
    "time.time": "clock", "time.monotonic": "clock", "open": "files",
}


@dataclass
class Function:
    name: str
    line: int
    declared: tuple[str, ...] | None
    cached: bool
    uses: set[str] = field(default_factory=set)


@dataclass
class Module:
    name: str
    path: Path
    tree: ast.Module
    forbids: tuple[str, ...] = ()
    imports: set[str] = field(default_factory=set)
    names: dict[str, str] = field(default_factory=dict)
    functions: list[Function] = field(default_factory=list)


def dotted(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id

    if isinstance(node, ast.Attribute):
        base = dotted(node.value)

        return f"{base}.{node.attr}" if base else None

    return None


def load(root: Path, package: str) -> dict[str, Module]:
    modules = {}

    for path in sorted((root / package).rglob("*.py")):
        parts = list(path.relative_to(root).with_suffix("").parts)
        name = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
        modules[name] = Module(name, path, parse(path.read_text(), str(path)))

    for module in modules.values():
        read_imports(module, modules)
        read_functions(module)

    return modules


def read_imports(module: Module, modules: dict[str, Module]) -> None:
    for node in ast.walk(module.tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                module.imports.add(alias.name)
                module.names[alias.asname or alias.name.split(".")[0]] = (
                    alias.name if alias.asname else alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""

            if node.level:
                here = module.name.split(".")
                is_package = module.path.name == "__init__.py"
                kept = here[:len(here) - node.level + is_package]
                base = ".".join([*kept, base] if base else kept)

            module.imports.add(base)

            for alias in node.names:
                full = f"{base}.{alias.name}"
                module.names[alias.asname or alias.name] = full

                if full in modules:
                    module.imports.add(full)


def read_functions(module: Module) -> None:
    for node in module.tree.body:
        if isinstance(node, ast.Assign) and dotted(node.targets[0]) == "__forbids__":
            module.forbids = tuple(ast.literal_eval(node.value))

        members = node.body if isinstance(node, ast.ClassDef) else [node]
        prefix = f"{node.name}." if isinstance(node, ast.ClassDef) else ""

        for item in members:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                module.functions.append(read_function(item, prefix, module))


def read_function(node: ast.FunctionDef, prefix: str, module: Module) -> Function:
    declared, cached = None, False

    for mark in node.decorator_list:
        name = dotted(mark.func if isinstance(mark, ast.Call) else mark) or ""
        last = name.split(".")[-1]
        cached = cached or last in CACHES

        if last == "effects" and isinstance(mark, ast.Call):
            declared = tuple(ast.literal_eval(a) for a in mark.args)

    function = Function(f"{module.name}.{prefix}{node.name}", node.lineno, declared, cached)
    local = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)
             and isinstance(n.ctx, ast.Store)}
    local |= {n.arg for n in ast.walk(node.args) if isinstance(n, ast.arg)}

    for statement in node.body:
        for child in ast.walk(statement):
            name = dotted(child)

            if name and name.split(".")[0] not in local:
                head, _, rest = name.partition(".")
                full = module.names.get(head, f"{module.name}.{head}" if head != "open" else head)
                function.uses.add(f"{full}.{rest}" if rest else full)

    return function


def effects_of(functions: dict[str, Function]) -> dict[str, dict[str, str]]:
    """Per function: effect -> the callee it came from, following calls to a fixed point."""
    found = {name: {effect: name for effect in function.declared or ()}
             for name, function in functions.items()}

    for name, function in functions.items():
        for used in function.uses & BUILTIN_EFFECTS.keys():
            found[name].setdefault(BUILTIN_EFFECTS[used], used)

    changed = True

    while changed:
        changed = False

        for name, function in functions.items():
            for used in function.uses & functions.keys():
                for effect in found[used]:
                    if effect not in found[name]:
                        found[name][effect] = used
                        changed = True

    return found


def forbidden_import(module: Module, modules: dict[str, Module]) -> list[str] | None:
    """The import chain from module to something it forbids, if there is one."""
    chains, seen = [[module.name]], {module.name}

    while chains:
        chain = chains.pop(0)

        for name in sorted(modules[chain[-1]].imports):
            if any(name == f or name.startswith(f"{f}.") for f in module.forbids):
                return [*chain, name]

            if name in modules and name not in seen:
                seen.add(name)
                chains.append([*chain, name])

    return None


def check(package: str, root: str | Path = ".") -> list[str]:
    """Every broken import rule and undeclared effect in a package, one line each."""
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 5000))
    modules = load(Path(root), package)
    problems = []

    for module in modules.values():
        chain = forbidden_import(module, modules) if module.forbids else None

        if chain:
            problems.append(f"{module.path}: {module.name} forbids {chain[-1]}, "
                            f"but imports it: {' -> '.join(chain)}")

    functions = {f.name: f for module in modules.values() for f in module.functions}
    paths = {f.name: module.path for module in modules.values() for f in module.functions}

    for name, found in effects_of(functions).items():
        function = functions[name]
        where = f"{paths[name]}:{function.line}: {name}()"

        if function.declared is not None:
            for effect in sorted(found.keys() - set(function.declared)):
                allowed = ", ".join(function.declared) or "none"
                problems.append(f"{where} declares effects {allowed}, but has effect "
                                f"`{effect}` through {found[effect]}()")

        if function.cached and found:
            problems.append(f"{where} is cached, but has effects {', '.join(sorted(found))}: "
                            f"a cache hit would skip them")

    return problems
