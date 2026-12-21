#!/usr/bin/env python3
"""Finite execution checks for the four HW6 Funny examples (int32 model)."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "homeworks" / "hw3"))
from checker import check  # noqa: E402

MIN, MAX = -(2**31), 2**31 - 1


def i32(value):
    return (value + 2**31) % 2**32 - 2**31


def eval_expr(node, env):
    kind = node["type"]
    if kind == "Integer":
        return i32(int(node["value"]))
    if kind == "Boolean":
        return node["value"]
    if kind == "Name":
        return env[node["name"]]
    if kind == "Unary":
        value = eval_expr(node["operand"], env)
        return i32(-value) if node["operator"] == "-" else not value
    if kind == "Binary":
        op = node["operator"]
        left = eval_expr(node["left"], env)
        if op == "and":
            return left and eval_expr(node["right"], env)
        if op == "or":
            return left or eval_expr(node["right"], env)
        right = eval_expr(node["right"], env)
        if op == "+": return i32(left + right)
        if op == "-": return i32(left - right)
        if op == "*": return i32(left * right)
        if op == "/":
            if right == 0: raise ZeroDivisionError
            quotient = abs(left) // abs(right)
            return i32(-quotient if (left < 0) != (right < 0) else quotient)
        if op == "==": return left == right
        if op == "!=": return left != right
        if op == "<": return left < right
        if op == "<=": return left <= right
        if op == ">": return left > right
        if op == ">=": return left >= right
        if op == "->": return (not left) or eval_expr(node["right"], env)
    raise ValueError(f"Unsupported expression node: {kind}")


class Program:
    def __init__(self, examples_dir=None, max_steps=1_000_000):
        examples_dir = Path(examples_dir) if examples_dir else Path(__file__).parent / "examples"
        self.functions = {}
        self.max_steps = max_steps
        for path in sorted(examples_dir.glob("*.funny")):
            result = check(path.read_text(encoding="utf-8"))
            if result["diagnostics"]:
                raise AssertionError(f"{path.name}: HW3 diagnostics {result['diagnostics']}")
            for fn in result["ast"]["definitions"]:
                self.functions[fn["name"]] = fn

    def call(self, name, *args):
        fn = self.functions[name]
        if len(args) != len(fn["params"]) or any(type(v) is not int or not MIN <= v <= MAX for v in args):
            raise ValueError("Wrong argument count or non-int32 input")
        env = {p["name"]: v for p, v in zip(fn["params"], args)}
        if fn.get("requires") is not None and not eval_expr(fn["requires"], env):
            raise ValueError("requires is false")
        self.steps = 0
        self.execute(fn["body"], env)
        if fn.get("ensures") is not None and not eval_expr(fn["ensures"], env):
            raise AssertionError(f"ensures is false in {name}{args}: {env}")
        result = tuple(env[v["name"]] for v in fn["returns"])
        return result[0] if len(result) == 1 else result

    def execute(self, node, env):
        self.steps += 1
        if self.steps > self.max_steps:
            raise RuntimeError("instruction limit exceeded")
        kind = node["type"]
        if kind == "Block":
            for statement in node["statements"]:
                self.execute(statement, env)
        elif kind == "Assign":
            env[node["target"]["name"]] = eval_expr(node["value"], env)
        elif kind == "If":
            branch = node["then"] if eval_expr(node["condition"], env) else node.get("otherwise")
            if branch is not None: self.execute(branch, env)
        elif kind == "While":
            while eval_expr(node["condition"], env):
                self.execute(node["body"], env)
        else:
            raise ValueError(f"Unsupported statement node: {kind}")


def run_checks():
    program = Program()
    count = 0
    for x in range(-100, 101):
        if x == MIN: continue
        assert program.call("absolute", x) == abs(x)
        count += 1
    assert program.call("absolute", MAX) == MAX
    count += 1
    for a in range(-100, 101):
        for b in (-100, -1, 0, 1, 100):
            assert program.call("sort_pair", a, b) == (min(a, b), max(a, b))
            count += 1
    for n in list(range(101)) + [1000, 46340]:
        assert program.call("sum_to", n) == n * (n + 1) // 2
        count += 1
    for x in range(101):
        for y in range(1, 21):
            assert program.call("divide", x, y) == divmod(x, y)
            count += 1
    for name, args in (("absolute", (MIN,)), ("sum_to", (-1,)),
                       ("sum_to", (46341,)), ("divide", (-1, 2)),
                       ("divide", (10, 0)), ("divide", (10, -1))):
        try:
            program.call(name, *args)
        except ValueError as error:
            assert str(error) == "requires is false", (name, args, error)
        else:
            raise AssertionError(f"{name}{args} should violate requires")
    return count, 6


if __name__ == "__main__":
    tested, rejected = run_checks()
    print(f"HW3 syntax/name/type diagnostics: [] (4 Funny files)")
    print("Arithmetic model: signed int32, matching HW4/JVM scalar semantics")
    print(f"{tested} valid inputs matched independent results; {rejected} invalid inputs rejected")
    print("Finite tests supplement, but do not replace, the manual proof in REPORT.md.")
