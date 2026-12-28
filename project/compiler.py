"""Funny → HW3 → HW4 TAC/CFG → Java → JVM class files."""

import argparse
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

from homeworks.hw4.ir import compile_source

RUNTIME = Path(__file__).with_name('runtime')
MODULE = 'FunnyModule'
TYPES = {'int': 'int', 'bool': 'boolean', 'int[]': 'ImmutableIntArray'}
BINARY = dict(add='+', sub='-', mul='*', eq='==', ne='!=', lt='<', le='<=', gt='>', ge='>=')


class SourceError(ValueError):
    def __init__(self, diagnostics):
        self.diagnostics = diagnostics


def return_type(types):
    if len(types) == 1:
        return TYPES[types[0]]
    return 'int[]' if all(t == 'int' for t in types) else 'Object[]'


def operand(value):
    return str(value).lower() if isinstance(value, bool) else str(value)


def emit_module(ir):
    functions = ir['functions']
    aliases = {name: f'funnyMethod{index}' for index, name in enumerate(functions)}
    lines = [f'public final class {MODULE} {{', f'  private {MODULE}() {{}}']
    for name, fn in functions.items():
        params = fn['params']
        values = fn['values']
        ret = return_type(fn['return_types'])
        signature = ', '.join(f'{TYPES[values[s]["type"]]} {s}' for s in params)
        lines.append(f'  public static {ret} {aliases[name]}({signature}) {{')
        for slot, info in values.items():
            if slot not in params:
                typ = TYPES[info['type']]
                initial = {'int': '0', 'boolean': 'false', 'ImmutableIntArray': 'null'}[typ]
                lines.append(f'    {typ} {slot} = {initial};')
        ids = {block['label']: i for i, block in enumerate(fn['blocks'])}
        lines += [f'    int pc = {ids[fn["entry"]]};', '    while (true) {', '      switch (pc) {']
        for block in fn['blocks']:
            lines.append(f'        case {ids[block["label"]]}: {{')
            for i, inst in enumerate(block['instructions']):
                for statement in emit_instruction(inst, i, ret, ids, functions, aliases):
                    lines.append('          ' + statement)
            lines.append('        }')
        lines += ['        default: throw new AssertionError(pc);', '      }', '    }', '  }']
    lines.append('}')
    return '\n'.join(lines) + '\n', {alias: name for name, alias in aliases.items()}


def emit_instruction(inst, index, ret, ids, functions, aliases):
    op = inst['op']
    args = list(map(operand, inst['args']))
    results = inst['results']
    if op == 'spec':
        return []
    if op == 'jump':
        return [f'pc = {ids[inst["targets"][0]]};', 'continue;']
    if op == 'branch':
        yes, no = (ids[target] for target in inst['targets'])
        return [f'pc = {args[0]} ? {yes} : {no};', 'continue;']
    if op == 'return':
        expr = args[0] if len(args) == 1 else f'new {ret} {{ {", ".join(args)} }}'
        return [f'return {expr};']
    if op == 'call':
        callee = inst['callee']
        call = f'{aliases[callee]}({", ".join(args)})'
        if len(results) == 1:
            return [f'{results[0]} = {call};']
        types = functions[callee]['return_types']
        kind = return_type(types)
        temp = f'tuple{index}'
        casts = ['' if kind == 'int[]' else f'({TYPES[t]}) ' for t in types]
        return [f'{kind} {temp} = {call};'] + [
            f'{dst} = {cast}{temp}[{i}];' for i, (dst, cast) in enumerate(zip(results, casts))
        ]
    if op in BINARY:
        expr = f'{args[0]} {BINARY[op]} {args[1]}'
    elif op == 'copy':
        expr = args[0]
    elif op == 'neg':
        expr = f'-({args[0]})'
    elif op == 'div':
        # A helper with variable operands preserves a JVM trap even for 1 / 0.
        expr = f'FunnyLauncher.divide({args[0]}, {args[1]})'
    elif op in {'length', 'get', 'set'}:
        method = 'with' if op == 'set' else op
        expr = f'{args[0]}.{method}({", ".join(args[1:])})'
    else:
        raise ValueError(f'Unsupported IR instruction: {op}')
    return [f'{results[0]} = {expr};']


def restore_method_names(data, names):
    """Rename constant-pool UTF8 entries, preserving CP indexes and descriptors.

    This permits valid Funny names that Java source reserves (e.g. class).
    Generated aliases only occur as method names in this module (javac -g:none).
    """
    replacements = {a.encode('ascii'): b.encode('ascii') for a, b in names.items()}
    count, = struct.unpack_from('>H', data, 8)
    fixed = {3: 4, 4: 4, 5: 8, 6: 8, 7: 2, 8: 2, 9: 4, 10: 4, 11: 4,
             12: 4, 15: 3, 16: 2, 17: 4, 18: 4, 19: 2, 20: 2}
    chunks = [data[:10]]
    pos, index = 10, 1
    while index < count:
        tag = data[pos]
        if tag == 1:
            size, = struct.unpack_from('>H', data, pos + 1)
            key = data[pos + 3:pos + 3 + size]
            value = replacements.get(key, key)
            chunks.append(b'\x01' + struct.pack('>H', len(value)) + value)
            pos += 3 + size
        else:
            end = pos + 1 + fixed[tag]
            chunks.append(data[pos:end])
            pos = end
        index += 2 if tag in (5, 6) else 1
    chunks.append(data[pos:])
    return b''.join(chunks)


def compile_file(source, out, *, optimize=True):
    result = compile_source(source.read_text(encoding='utf-8'), constants=optimize,
                            algebra=optimize, dce=optimize)
    if result['diagnostics']:
        raise SourceError(result['diagnostics'])
    java, names = emit_module(result['after' if optimize else 'before'])
    with TemporaryDirectory() as working:
        work = Path(working)
        java_file = work / f'{MODULE}.java'
        java_file.write_text(java, encoding='utf-8')
        subprocess.run(['javac', '--release', '11', '-g:none', '-d', str(work), str(java_file),
                        str(RUNTIME / 'ImmutableIntArray.java'), str(RUNTIME / 'FunnyLauncher.java')],
                       check=True)
        module = work / f'{MODULE}.class'
        module.write_bytes(restore_method_names(module.read_bytes(), names))
        out.mkdir(parents=True, exist_ok=True)
        for artifact in work.glob('*.class'):
            shutil.copyfile(artifact, out / artifact.name)
    return out / f'{MODULE}.class'


def jvm_args(text):
    args = json.loads(text)
    def is_int(value):
        return type(value) is int and -(2**31) <= value < 2**31
    if not isinstance(args, list):
        raise ValueError('--args must be a JSON list')
    result = []
    for arg in args:
        if is_int(arg):
            result.append(str(arg))
        elif isinstance(arg, list) and all(map(is_int, arg)):
            result.append('[' + ','.join(map(str, arg)) + ']')
        else:
            raise ValueError('--args accepts only int32 values and one-dimensional arrays of int32')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('compile', 'run'):
        command = commands.add_parser(name)
        command.add_argument('source', type=Path)
        command.add_argument('-o', '--out', type=Path, default=Path('project/build'))
        command.add_argument('--no-opt', action='store_true')
        if name == 'run':
            command.add_argument('--function', default='main')
            command.add_argument('--args', default='[]', help='JSON list of scalar/array arguments')
    opts = parser.parse_args(argv)
    try:
        args = jvm_args(opts.args) if opts.command == 'run' else []
        artifact = compile_file(opts.source, opts.out, optimize=not opts.no_opt)
        if opts.command == 'compile':
            print(artifact)
            return 0
        return subprocess.run(['java', '-cp', str(opts.out), 'FunnyLauncher',
                               opts.function, *args]).returncode
    except SourceError as exc:
        print(json.dumps(exc.diagnostics, ensure_ascii=False, indent=2), file=sys.stderr)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f'Compiler: {exc}', file=sys.stderr)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
