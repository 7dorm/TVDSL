"""Write three-address IR to before.ir and after.ir and print a JSON report."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from homeworks.hw3.checker import check

from .analysis import analyze, optimize
from .semantics import int32


BINARY_OPS = {
    "+": "add", "-": "sub", "*": "mul", "/": "div",
    "==": "eq", "!=": "ne", "<": "lt", "<=": "le", ">": "gt", ">=": "ge",
}


def slot(node):
    return f"s{node['symbol_id']}"


def integer(digits):
    # Reducing each prefix keeps even very long literals within the target width.
    value = 0
    for digit in digits:
        value = int32(10 * value + int(digit))
    return value


class Lowering:
    def __init__(self, definition, symbols):
        self.symbols = symbols
        self.blocks = []
        self.values = {}
        self.next_label = 0
        self.next_temp = 0
        for key in ("params", "returns", "locals"):
            for declaration in definition[key]:
                symbol = symbols[declaration["symbol_id"]]
                self.values[slot(declaration)] = {
                    "kind": symbol["kind"],
                    "name": symbol["name"],
                    "type": symbol["inferred_type"],
                }

    def label(self):
        label = f"B{self.next_label}"
        self.next_label += 1
        return label

    def start(self, label):
        self.blocks.append({"label": label, "instructions": []})

    def temp(self, type_):
        name = f"t{self.next_temp}"
        self.next_temp += 1
        self.values[name] = {"kind": "temporary", "type": type_}
        return name

    def emit(self, op, args=(), results=(), **fields):
        self.blocks[-1]["instructions"].append(
            dict(op=op, args=list(args), results=list(results), **fields))

    def result(self, op, args, type_):
        result = self.temp(type_)
        self.emit(op, args, (result,))
        return result

    def call(self, node):
        args = [self.expression(arg) for arg in node["args"]]
        signature = self.symbols[node["symbol_id"]]
        results = [self.temp(type_) for type_ in signature["returns"]]
        if signature["kind"] == "builtin":
            self.emit("length", args, results)
        else:
            self.emit("call", args, results, callee=signature["name"])
        return results

    def expression(self, node):
        kind, type_ = node["type"], node["inferred_type"]
        if kind == "Name":
            return slot(node)
        if kind == "Integer":
            return integer(node["value"])
        if kind == "Boolean":
            return node["value"]
        if kind == "Call":
            result, = self.call(node)
            return result
        if kind == "Unary":
            return self.result("neg", [self.expression(node["operand"])], type_)
        if kind == "Binary":
            args = [self.expression(node["left"]), self.expression(node["right"])]
            return self.result(BINARY_OPS[node["operator"]], args, type_)
        if kind == "Index":
            args = [self.expression(node["array"]), self.expression(node["index"])]
            return self.result("get", args, type_)
        if kind == "ArraySet":
            index, = node["indices"]
            args = [self.expression(node["array"]), self.expression(index),
                    self.expression(node["value"])]
            return self.result("set", args, type_)
        raise ValueError(f"Unexpected executable expression: {kind}")

    def condition(self, node, on_true, on_false):
        op = node.get("operator")
        if op == "not":
            self.condition(node["operand"], on_false, on_true)
        elif op in {"and", "or", "->"}:
            rhs = self.label()
            targets = {"and": (rhs, on_false), "or": (on_true, rhs), "->": (rhs, on_true)}
            self.condition(node["left"], *targets[op])
            self.start(rhs)
            self.condition(node["right"], on_true, on_false)
        else:
            self.emit("branch", [self.expression(node)], targets=[on_true, on_false])

    def jump(self, label):
        self.emit("jump", targets=[label])

    def spec(self, kind, predicate):
        if predicate is None:
            return
        bindings = set()
        pending = [predicate]
        while pending:
            value = pending.pop()
            if isinstance(value, dict):
                if value.get("type") == "Name" and slot(value) in self.values:
                    bindings.add(slot(value))
                pending.extend(value.values())
            elif isinstance(value, list):
                pending.extend(value)
        names = sorted(bindings)
        self.emit("spec", names, kind=kind, bindings=names, predicate=deepcopy(predicate))

    def statement(self, node):
        kind = node["type"]
        if kind == "Block":
            for item in node["statements"]:
                self.statement(item)
        elif kind == "Assign":
            self.emit("copy", [self.expression(node["value"])], [slot(node["target"])])
        elif kind == "TupleAssign":
            results = self.call(node["value"])
            for target, result in zip(node["targets"], results):
                self.emit("copy", [result], [slot(target)])
        elif kind == "If":
            then, end = self.label(), self.label()
            otherwise = self.label() if node["otherwise"] is not None else end
            self.condition(node["condition"], then, otherwise)
            self.start(then)
            self.statement(node["then"])
            self.jump(end)
            if otherwise != end:
                self.start(otherwise)
                self.statement(node["otherwise"])
                self.jump(end)
            self.start(end)
        elif kind == "While":
            header, body, end = self.label(), self.label(), self.label()
            self.jump(header)
            self.start(header)
            self.spec("invariant", node["invariant"])
            self.condition(node["condition"], body, end)
            self.start(body)
            self.statement(node["body"])
            self.jump(header)
            self.start(end)
        elif kind in {"Assert", "Assume"}:
            self.spec(kind.lower(), node["predicate"])
        else:
            raise ValueError(f"Unexpected statement: {kind}")

    def function(self, definition):
        entry = self.label()
        self.start(entry)
        self.spec("requires", definition["requires"])
        self.statement(definition["body"])
        self.spec("ensures", definition["ensures"])
        returns = [slot(declaration) for declaration in definition["returns"]]
        self.emit("return", returns)
        return {
            "entry": entry,
            "params": [slot(declaration) for declaration in definition["params"]],
            "return_types": [self.values[name]["type"] for name in returns],
            "values": self.values,
            "blocks": self.blocks,
        }


def build_ir(ast, symbols):
    """Build IR from a HW3 result with no diagnostics."""
    symbols = {symbol["id"]: symbol for symbol in symbols}
    functions, formulas = {}, {}
    for definition in ast["definitions"]:
        name = definition["name"]
        if definition["type"] == "Function":
            functions[name] = Lowering(definition, symbols).function(definition)
        else:
            formulas[name] = deepcopy(definition)
    return {"functions": functions, "formulas": formulas}


def compile_source(source, *, constants=True, algebra=True, dce=True):
    checked = check(source)
    if checked["diagnostics"]:
        return {"diagnostics": checked["diagnostics"]}
    before = build_ir(checked["ast"], checked["symbols"])
    after = optimize(before, constants=constants, algebra=algebra, dce=dce)
    return {
        "diagnostics": [],
        "before": before,
        "after": after,
        "analysis": {"before": analyze(before), "after": analyze(after)},
    }


def format_instruction(instruction):
    op = instruction["op"]
    operands = [arg if isinstance(arg, str) else json.dumps(arg) for arg in instruction["args"]]
    if op == "call":
        body = f"call {instruction['callee']}({', '.join(operands)})"
    elif op == "spec":
        bindings = ", ".join(f"{slot}={arg}" for slot, arg in zip(instruction["bindings"], operands))
        predicate = json.dumps(instruction["predicate"], ensure_ascii=False)
        body = f"spec {instruction['kind']}({bindings}) {predicate}"
    else:
        operands.extend(instruction.get("targets", []))
        body = f"{op} {', '.join(operands)}" if operands else op

    results = ", ".join(instruction["results"])
    return f"{results} = {body}" if results else body


def format_ir(module):
    functions = []
    for name, routine in module["functions"].items():
        params = ", ".join(routine["params"])
        lines = [f"function {name}({params}) {{"]
        for block in routine["blocks"]:
            lines.append(f"{block['label']}:")
            lines.extend(f"    {format_instruction(item)}" for item in block["instructions"])
        lines.append("}")
        functions.append("\n".join(lines) + "\n")
    return "\n".join(functions)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    source = cli.add_mutually_exclusive_group(required=True)
    source.add_argument("--text", help="Funny source text")
    source.add_argument("--file", type=Path, help="UTF-8 Funny source file")
    cli.add_argument("--no-opt", action="store_true", help="Disable all optimizations")
    cli.add_argument("--no-const", action="store_true", help="Disable constant propagation and folding")
    cli.add_argument("--no-simplify", action="store_true", help="Disable algebraic simplification")
    cli.add_argument("--no-dce", action="store_true", help="Disable dead code elimination")
    args = cli.parse_args()
    try:
        code = args.text if args.text is not None else args.file.read_bytes().decode("utf-8")
    except (OSError, UnicodeError) as error:
        cli.exit(1, f"{error}\n")
    try:
        result = compile_source(
            code,
            constants=not (args.no_opt or args.no_const),
            algebra=not (args.no_opt or args.no_simplify),
            dce=not (args.no_opt or args.no_dce),
        )
        output = json.dumps(result, ensure_ascii=False, indent=2)
        if not result["diagnostics"]:
            destinations = {version: Path(f"{version}.ir") for version in ("before", "after")}
            for path in destinations.values():
                if args.file is not None and path.resolve() == args.file.resolve():
                    cli.exit(1, f"IR output would overwrite the input file: {path}\n")
                if path.is_dir():
                    cli.exit(1, f"IR output path is a directory: {path}\n")
            with TemporaryDirectory(dir=Path.cwd()) as staging:
                for version, path in destinations.items():
                    (Path(staging) / path).write_text(format_ir(result[version]), encoding="utf-8")
                for path in destinations.values():
                    (Path(staging) / path).replace(path)
    except OSError as error:
        cli.exit(1, f"Could not write IR files: {error}\n")
    except RecursionError:
        result = {"diagnostics": [{"phase": "ir", "code": "nesting",
                                   "message": "Слишком большая вложенность для генерации IR"}]}
        output = json.dumps(result, ensure_ascii=False, indent=2)
    print(output)
    return 1 if result["diagnostics"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
