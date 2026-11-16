"""CFG, liveness, local optimizations and temporary allocation for Funny IR."""

from copy import deepcopy

from .semantics import SCALAR_OPS, scalar


# Division, array operations and calls can fail even when their results are dead.
PURE_OPS = (SCALAR_OPS.keys() - {"div"}) | {"copy"}


def uses(instruction):
    return {arg for arg in instruction["args"] if isinstance(arg, str)}


def cfg(routine):
    return {block["label"]: list(block["instructions"][-1].get("targets", []))
            for block in routine["blocks"]}


def liveness(routine):
    successors = cfg(routine)
    upwards, definitions = {}, {}
    for block in routine["blocks"]:
        used, defined = set(), set()
        for instruction in block["instructions"]:
            used.update(uses(instruction) - defined)
            defined.update(instruction["results"])
        upwards[block["label"]] = used
        definitions[block["label"]] = defined

    live_in = {label: set() for label in successors}
    live_out = {label: set() for label in successors}
    changed = True
    while changed:
        changed = False
        for label in reversed(successors):
            outgoing = set().union(*(live_in[child] for child in successors[label]))
            incoming = upwards[label] | (outgoing - definitions[label])
            if incoming != live_in[label]:
                changed = True
            live_in[label], live_out[label] = incoming, outgoing
    return live_in, live_out


def simplify(op, args):
    if op == "add" and 0 in args:
        return args[1] if args[0] == 0 else args[0]
    if op in {"sub", "div"} and args[1] == (0 if op == "sub" else 1):
        return args[0]
    if op == "mul":
        if 0 in args:
            return 0
        if 1 in args:
            return args[1] if args[0] == 1 else args[0]
    return None


def rewrite_block(block, constants, algebra):
    known = {}
    for instruction in block["instructions"]:
        op, args = instruction["op"], instruction["args"]
        if constants:
            args = [known.get(arg, arg) for arg in args]
            instruction["args"] = args
        value = None
        if (constants and op in SCALAR_OPS
                and all(not isinstance(arg, str) for arg in args)
                and (op != "div" or args[1] != 0)):
            value = scalar(op, args)
        elif algebra:
            value = simplify(op, args)
        if value is not None:
            instruction.update(op="copy", args=[value])
        for result in instruction["results"]:
            known.pop(result, None)
        if constants and instruction["op"] == "copy":
            value, = instruction["args"]
            if not isinstance(value, str):
                result, = instruction["results"]
                known[result] = value


def eliminate_dead(routine):
    changed = True
    while changed:
        changed = False
        _, live_out = liveness(routine)
        for block in routine["blocks"]:
            live = live_out[block["label"]].copy()
            kept = []
            for instruction in reversed(block["instructions"]):
                results = set(instruction["results"])
                op = instruction["op"]
                self_copy = op == "copy" and instruction["args"] == instruction["results"]
                if self_copy or (op in PURE_OPS and not results & live):
                    changed = True
                    continue
                kept.append(instruction)
                live.difference_update(results)
                live.update(uses(instruction))
            block["instructions"] = list(reversed(kept))


def optimize(module, *, constants=True, algebra=True, dce=True):
    """Return a separate IR module with the selected passes applied."""
    result = deepcopy(module)
    for routine in result["functions"].values():
        for block in routine["blocks"]:
            rewrite_block(block, constants, algebra)
        if dce:
            eliminate_dead(routine)
        active = set()
        for block in routine["blocks"]:
            for instruction in block["instructions"]:
                active.update(uses(instruction))
                active.update(instruction["results"])
        routine["values"] = {
            name: value for name, value in routine["values"].items()
            if value["kind"] != "temporary" or name in active
        }
    return result


def interference(routine, live_out):
    graph = {name: set() for name, value in routine["values"].items()
             if value["kind"] == "temporary"}
    for block in routine["blocks"]:
        live = live_out[block["label"]] & graph.keys()
        for instruction in reversed(block["instructions"]):
            results = set(instruction["results"]) & graph.keys()
            for result in results:
                neighbors = (live | results) - {result}
                graph[result].update(neighbors)
                for neighbor in neighbors:
                    graph[neighbor].add(result)
            live.difference_update(results)
            live.update(uses(instruction) & graph.keys())
    return graph


def color_graph(graph):
    colors = {}
    for vertex in sorted(graph, key=lambda name: (-len(graph[name]), name)):
        occupied = {colors[neighbor] for neighbor in graph[vertex] if neighbor in colors}
        color = 0
        while color in occupied:
            color += 1
        colors[vertex] = color
    return colors


def analyze(module):
    analysis = {}
    for name, routine in module["functions"].items():
        live_in, live_out = liveness(routine)
        graph = interference(routine, live_out)
        colors = color_graph(graph)
        analysis[name] = {
            "cfg": cfg(routine),
            "liveness": {label: {"in": sorted(live_in[label]), "out": sorted(live_out[label])}
                         for label in live_in},
            "interference": {vertex: sorted(neighbors) for vertex, neighbors in graph.items()},
            "colors": colors,
            "metrics": {
                "instructions": sum(len(block["instructions"]) for block in routine["blocks"]),
                "temporaries": len(graph),
                "colors": len(set(colors.values())),
            },
        }
    return analysis
