"""JVM-style scalar semantics and an interpreter for checking the IR."""

import operator


def int32(value):
    return (value + 2**31) % 2**32 - 2**31


def divide(left, right):
    quotient = abs(left) // abs(right)
    return -quotient if (left < 0) != (right < 0) else quotient


SCALAR_OPS = {
    "neg": operator.neg,
    "add": operator.add, "sub": operator.sub, "mul": operator.mul, "div": divide,
    "eq": operator.eq, "ne": operator.ne, "lt": operator.lt, "le": operator.le,
    "gt": operator.gt, "ge": operator.ge,
}


def scalar(op, args):
    result = SCALAR_OPS[op](*args)
    return int32(result) if type(result) is int else result


def array_index(array, index):
    if not 0 <= index < len(array):
        raise IndexError(f"Funny array index out of bounds: {index}")
    return index


def execute(module, function, arguments, *, max_steps=100_000):
    """Execute a function, returning its results as a tuple in declaration order."""
    remaining = max_steps

    def invoke(name, inputs):
        nonlocal remaining
        routine = module["functions"][name]
        parameters = routine["params"]
        if len(inputs) != len(parameters):
            raise ValueError(f"{name} expects {len(parameters)} arguments")
        values = dict(zip(parameters, inputs))
        blocks = {block["label"]: block["instructions"] for block in routine["blocks"]}
        label = routine["entry"]
        while True:
            for instruction in blocks[label]:
                remaining -= 1
                if remaining < 0:
                    raise RuntimeError("IR instruction limit exceeded")
                op = instruction["op"]
                if op == "spec":
                    continue
                args = [values[arg] if isinstance(arg, str) else arg
                        for arg in instruction["args"]]
                if op == "return":
                    return tuple(args)
                if op == "jump":
                    label, = instruction["targets"]
                    break
                if op == "branch":
                    on_true, on_false = instruction["targets"]
                    label = on_true if args[0] else on_false
                    break
                if op == "call":
                    results = invoke(instruction["callee"], args)
                elif op == "copy":
                    results = args
                elif op in SCALAR_OPS:
                    results = [scalar(op, args)]
                elif op == "length":
                    results = [len(args[0])]
                elif op == "get":
                    array, index = args
                    results = [array[array_index(array, index)]]
                elif op == "set":
                    array, index, value = args
                    index = array_index(array, index)
                    results = [array[:index] + (value,) + array[index + 1:]]
                else:
                    raise ValueError(f"Unknown IR operation: {op}")
                values.update(zip(instruction["results"], results))

    inputs = [int32(value) if isinstance(value, int) else tuple(map(int32, value))
              for value in arguments]
    return invoke(function, inputs)
