"""Run each project/examples/step* fixture against the Funny JVM compiler."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from project.compiler import SourceError, compile_file, jvm_args

EXAMPLES = Path(__file__).resolve().with_name('examples')

# (function, arguments, expected JVM output), independent of the compiler.
GOOD = {
    'good_basic': [('main', [], 7)],
    'good_parentheses': [('main', [], -3)],
    'good_precedence': [('main', [], 3)],
    'good_unary': [('main', [], 1)],
    'good_calls_single': [('main', [], 5)],
    'good_nested_calls': [('main', [], 8)],
    'good_chain_multi': [('split', [9], [4, 5]), ('main', [], 9)],
    'good_multi_return': [('swap', [1, 2], [2, 1]), ('main', [], 1)],
    'good_if_basic': [('abs', [-7], 7), ('abs', [3], 3)],
    'good_nested_if': [('choose', [8, 2], 8), ('choose', [-1, -3], -3), ('choose', [1, 4], 4)],
    'good_while_basic': [('sum', [0], 0), ('sum', [5], 10)],
    'good_while_nested': [('countdown', [4], 4), ('countdown', [0], 0)],
    'good_array_head': [('head', [[6, 9]], 6)],
    'good_arrays_read_copy': [('head', [[4, 7]], 4)],
    'good_array_update_nested': [('setdiag', [[0, 0, 9]], [1, 3, 9])],
    'good_array_update_sugar': [('setfirst', [[5, 6]], [42, 6])],
    'good_length_bounds': [('getlast', [[5, 6, 7]], 7)],
    'good_length_sum': [('sum2', [[5, 6, 7]], 12)],
    'good_requires_ensures': [('incpos', [6], 7)],
    'good_invariant_sum': [('sum', [5], 10)],
    'good_assert_assume': [('safe_div', [24, 6], 4)],
    'good_formulas_sorted': [('check_sorted', [[1, 2, 2]], 1), ('check_sorted', [[2, 1]], 0)],
    'good_recursion_fact': [('fact', [0], 1), ('fact', [6], 720)],
    'good_minmax_normalize': [('minmax', [[8, 3, 6]], [3, 8]),
                              ('normalize', [[8, 3, 6]], [3, 8, 6])],
}

# Syntax errors have a phase but no semantic error code.
BAD = {
    'bad_missing_semicolon': ('syntax', None),
    'bad_unknown_identifier': ('semantic', 'unknown_name'),
    'bad_arg_count': ('semantic', 'argument_count'),
    'bad_unknown_function': ('semantic', 'unknown_function'),
    'bad_multi_in_expr': ('semantic', 'result_count'),
    'bad_tuple_mismatch': ('semantic', 'tuple_count'),
    'bad_int_condition': ('semantic', 'type_mismatch'),
    'bad_missing_paren': ('syntax', None),
    'bad_modify_param': ('semantic', 'immutable_parameter'),
    'bad_modify_param_array': ('semantic', 'immutable_parameter'),
    'bad_index_not_int': ('semantic', 'type_mismatch'),
    'bad_length_on_int': ('semantic', 'type_mismatch'),
    'bad_ensures_unknown': ('semantic', 'unknown_name'),
    'bad_invariant_undeclared': ('semantic', 'unknown_name'),
    'bad_assert_nonpredicate': ('semantic', 'type_mismatch'),
    'bad_formula_arity': ('semantic', 'argument_count'),
    'bad_arg_mismatch_recursion': ('semantic', 'argument_count'),
    'bad_minmax_tuple_use': ('semantic', 'result_count'),
}


def check_file(source, out, both):
    if source.stem in BAD:
        wanted = BAD[source.stem]
        try:
            compile_file(source, out)
        except SourceError as error:
            actual = [(d['phase'], d.get('code')) for d in error.diagnostics]
            if wanted not in actual:
                raise AssertionError(f'expected diagnostic {wanted}, got {actual}') from error
            if out.exists():
                raise AssertionError('compiler produced an output directory for invalid source')
            return f'expected rejection: {wanted[1] or wanted[0]}'
        raise AssertionError(f'accepted invalid source; expected {wanted}')

    cases = GOOD[source.stem]
    for optimize in ((False, True) if both else (True,)):
        target = out / ('after' if optimize else 'before')
        compile_file(source, target, optimize=optimize)
        for function, args, expected in cases:
            result = subprocess.run(
                ['java', '-Xverify:all', '-cp', str(target), 'FunnyLauncher', function,
                 *jvm_args(json.dumps(args))],
                capture_output=True, text=True, timeout=15,
            )
            context = f'{function}{args} ({target.name})'
            if result.returncode:
                raise AssertionError(f'{context}: JVM exit {result.returncode}: {result.stderr.strip()}')
            if json.loads(result.stdout) != expected:
                raise AssertionError(f'{context}: expected {expected!r}, got {result.stdout.strip()}')
    return f'{len(cases)} JVM case(s), ' + ('before + after' if both else 'after')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--both', action='store_true', help='Run valid cases before and after HW4 optimization')
    args = parser.parse_args(argv)
    paths = sorted(EXAMPLES.glob('step*/**/*.funny'))
    stems = {p.stem for p in paths}
    expected = GOOD.keys() | BAD.keys()
    if not paths or len(stems) != len(paths) or stems != expected:
        print(f'Fixture inventory mismatch: no expectation={sorted(stems - expected)}, '
              f'no file={sorted(expected - stems)}, duplicate names={len(paths) - len(stems)}', file=sys.stderr)
        return 1
    if not all(shutil.which(exe) for exe in ('javac', 'java')):
        print('JDK required: put javac and java on PATH', file=sys.stderr)
        return 1
    failed = 0
    with TemporaryDirectory(prefix='funny-steps-') as tmp:
        for source in paths:
            label = source.relative_to(EXAMPLES).as_posix()
            try:
                detail = check_file(source, Path(tmp) / source.stem, args.both)
            except (SourceError, AssertionError, OSError, ValueError, subprocess.SubprocessError) as error:
                failed += 1
                detail = error.diagnostics if isinstance(error, SourceError) else str(error)
                print(f'FAIL {label}: {detail}', flush=True)
            else:
                print(f'PASS {label}: {detail}', flush=True)
    print(f'{len(paths) - failed}/{len(paths)} files passed; {failed} failed')
    return int(bool(failed))


if __name__ == '__main__':
    raise SystemExit(main())
