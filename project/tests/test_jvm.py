import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from project.compiler import SourceError, compile_file

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / 'project/examples/final/demo.funny'


@unittest.skipUnless(shutil.which('java') and shutil.which('javac'), 'JDK required')
class JvmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.outputs = [cls.root / 'before', cls.root / 'after']
        for out, optimized in zip(cls.outputs, (False, True)):
            compile_file(DEMO, out, optimize=optimized)

    def run_jvm(self, out, fn, *args):
        return subprocess.run(['java', '-Xverify:all', '-cp', str(out), 'FunnyLauncher', fn,
                               *(json.dumps(arg, separators=(',', ':')) for arg in args)],
                              capture_output=True, text=True, timeout=15)

    def test_reference_results(self):
        cases = [('main', (), 42), ('class', (2**31 - 1,), -(2**31)),
                 ('minmax', ([5, 1, 8, 2],), [1, 8]), ('minmax', ([-3],), [-3, -3]),
                 ('normalize', ([5, 2, 8, -3],), [-3, 8, 8, -3]),
                 ('copycheck', ([9],), [18, 77]), ('relay', ([4, 6],), [[4, 6], 2]),
                 ('mixed', ([],), [0, []]), ('fact', (6,), 720), ('fact', (0,), 1),
                 ('logic', (0,), 1), ('logic', (10,), 0), ('logic', (-1,), 0),
                 ('quot', (-17, 5), -3), ('quot', (-(2**31), -1), -(2**31)),
                 ('read', ([4, 5], 1), 5), ('update', ([4, 5], 1, -3), [4, -3]),
                 ('pair', (), [2, 3, 5]), ('overlap', (), 3)]
        for out in self.outputs:
            for function, args, expected in cases:
                with self.subTest(out=out.name, fn=function, args=args):
                    run = self.run_jvm(out, function, *args)
                    self.assertEqual(run.returncode, 0, run.stderr)
                    self.assertEqual(json.loads(run.stdout), expected)

    def test_jvm_exceptions(self):
        cases = [('trap', (), 'ArithmeticException'),
                 ('quot', (7, 0), 'ArithmeticException'),
                 ('read', ([], 0), 'ArrayIndexOutOfBoundsException'),
                 ('read', ([2], -1), 'ArrayIndexOutOfBoundsException'),
                 ('update', ([2], 1, 3), 'ArrayIndexOutOfBoundsException')]
        for out in self.outputs:
            for function, args, expected in cases:
                with self.subTest(out=out.name, fn=function, args=args):
                    run = self.run_jvm(out, function, *args)
                    self.assertNotEqual(run.returncode, 0)
                    self.assertIn(f'java.lang.{expected}', run.stderr)
                    self.assertIn('FunnyModule.' + function, run.stderr)
                    self.assertNotIn('InvocationTargetException', run.stderr)

    def test_public_abi(self):
        if not shutil.which('javap'):
            self.skipTest('javap not available')
        listing = subprocess.check_output(['javap', '-classpath', str(self.outputs[1]),
                                           'FunnyModule'], text=True)
        for declaration in ('public final class FunnyModule', 'public static int class(int);',
                            'public static int[] minmax(ImmutableIntArray);',
                            'public static ImmutableIntArray normalize(ImmutableIntArray);',
                            'public static java.lang.Object[] relay(ImmutableIntArray);'):
            self.assertIn(declaration, listing)

    def test_compile_rejects_bad_sources(self):
        cases = [('f(a:int[]) returns r:int {r=a+1;}', 'type_mismatch'),
                 ('f(a:int) returns r:int {a=2; r=a;}', 'immutable_parameter'),
                 ('f(a:int[]) returns r:int {a[0]=2; r=0;}', 'immutable_parameter'),
                 ('f() returns r:int {r=missing;}', 'unknown_name'),
                 ('pair() returns a:int,b:int {a=1;b=2;} '
                  'f() returns r:int uses a:int,b:int {r,a,b=pair();}', 'tuple_count'),
                 ('f() returns r:int {r=1}', None)]
        for i, (source, code) in enumerate(cases):
            with self.subTest(source=source):
                path = self.root / f'bad{i}.funny'
                out = self.root / f'badout{i}'
                path.write_text(source, encoding='utf-8')
                with self.assertRaises(SourceError) as error:
                    compile_file(path, out)
                diagnostics = error.exception.diagnostics
                self.assertEqual(diagnostics[0]['line'], 1)
                if code:
                    self.assertIn(code, [item.get('code') for item in diagnostics])
                self.assertFalse(out.exists())

    def test_cli_with_hw6_example(self):
        source = ROOT / 'homeworks/hw6/examples/divide.funny'
        out = self.root / 'hw6'
        run = subprocess.run([sys.executable, '-B', '-m', 'project.compiler', 'run',
                              str(source), '-o', str(out), '--function', 'divide',
                              '--args', '[17,5]'], cwd=ROOT, capture_output=True,
                             text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), [3, 2])
        self.assertTrue((out / 'FunnyModule.class').is_file())
