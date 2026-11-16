import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
import unittest

from homeworks.hw4.ir import format_ir
from homeworks.hw4.semantics import execute


HW4 = Path(__file__).resolve().parents[1]
ROOT = HW4.parents[1]
TEST_RESULTS = HW4 / "test_results"


def ops(module):
    return [item["op"] for block in module["functions"]["f"]["blocks"]
            for item in block["instructions"]]


class IRTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        TEST_RESULTS.mkdir(exist_ok=True)
        cls.results = Path(mkdtemp(prefix="run-", dir=TEST_RESULTS))
        print(f"HW4 test results: {cls.results}", file=sys.stderr)

    def compile(self, source, *flags, returncode=0):
        directory = self.results / self._testMethodName.removeprefix("test_")
        directory.mkdir()
        source_file = directory / "input.funny"
        source_file.write_text(source, encoding="utf-8")
        run = subprocess.run(
            [sys.executable, "-B", "-m", "homeworks.hw4.ir", "--file", source_file.name, *flags],
            cwd=directory, env={**os.environ, "PYTHONPATH": str(ROOT)},
            encoding="utf-8", capture_output=True,
        )
        if run.stdout:
            (directory / "report.json").write_text(run.stdout, encoding="utf-8")
        if run.stderr:
            (directory / "stderr.txt").write_text(run.stderr, encoding="utf-8")
        self.assertEqual(run.returncode, returncode, run.stderr)
        report = json.loads(run.stdout)
        if returncode == 0:
            self.assertEqual(report["diagnostics"], [])
            for version in ("before", "after"):
                ir = (directory / f"{version}.ir").read_text(encoding="utf-8")
                self.assertEqual(ir, format_ir(report[version]))
                self.assertIn("\nB0:\n", ir)
        return report, directory

    def assert_values(self, report, *cases):
        for version in ("before", "after"):
            for args, expected in cases:
                with self.subTest(version=version, args=args):
                    self.assertEqual(execute(report[version], "f", args), expected)

    def test_const(self):
        report, _ = self.compile(
            "f() returns r:int uses a {a=2+3; r=-(a*4-8/2);}",
            "--no-simplify", "--no-dce",
        )
        self.assertTrue({"add", "mul", "sub", "div", "neg"} <= set(ops(report["before"])))
        self.assertEqual(set(ops(report["after"])), {"copy", "return"})
        self.assert_values(report, ((), (-16,)))

    def test_algebra(self):
        report, _ = self.compile("""
        f(x:int) returns a:int,b:int,c:int,d:int,e:int,g:int,h:int,i:int {
            a=x+0; b=0+x; c=x-0; d=x*1;
            e=1*x; g=x*0; h=0*x; i=x/1;
        }
        """, "--no-const", "--no-dce")
        self.assertEqual(set(ops(report["after"])), {"copy", "return"})
        self.assert_values(report, ((-3,), (-3, -3, -3, -3, -3, 0, 0, -3)))

    def test_dead(self):
        report, _ = self.compile(
            "f(x:int) returns r:int uses dead {dead=x*8; r=x+1; r=x; r=r;}",
            "--no-const", "--no-simplify",
        )
        self.assertIn("mul", ops(report["before"]))
        self.assertEqual(ops(report["after"]), ["copy", "return"])
        self.assert_values(report, ((7,), (7,)))

    def test_while(self):
        report, directory = self.compile("""
        f(n:int) returns r:int uses i,step,dead {
            i=0;
            r=0;
            while (i < n) {
                step=1+1;
                r=(r+step)*1;
                dead=i*8;
                i=i+1;
            }
        }
        """)
        self.assertIn("mul", ops(report["before"]))
        self.assertNotIn("mul", ops(report["after"]))
        for version in ("before", "after"):
            ir = (directory / f"{version}.ir").read_text(encoding="utf-8")
            self.assertIn("    jump B1\nB3:", ir)
            self.assertEqual(report["analysis"][version]["f"]["cfg"]["B2"], ["B1"])
        self.assert_values(report, ((0,), (0,)), ((1,), (2,)), ((5,), (10,)))

    def test_nested(self):
        report, _ = self.compile("""
        f(n:int,m:int) returns r:int uses i,j {
            i=0;
            r=0;
            while (i < n) {
                j=0;
                while (j < m) {
                    r=(r+1)*1;
                    j=(j+1)-0;
                }
                i=i+1;
            }
        }
        """)
        self.assertTrue({"mul", "sub"}.isdisjoint(ops(report["after"])))
        self.assert_values(report, ((3, 0), (0,)), ((0, 3), (0,)), ((3, 4), (12,)))

    def test_if(self):
        report, directory = self.compile(
            "f(x:int) returns r:int {if (x > 0) r=x+0; else r=0;}", "--no-opt",
        )
        self.assertEqual(report["before"], report["after"])
        ir = (directory / "after.ir").read_text(encoding="utf-8")
        self.assertIn("branch t0, B1, B3", ir)
        self.assert_values(report, ((-1,), (0,)), ((5,), (5,)))

    def test_trap(self):
        report, _ = self.compile("f(x:int) returns r:int uses dead {dead=(7/x)*0; r=2;}")
        self.assertIn("div", ops(report["after"]))
        self.assertNotIn("mul", ops(report["after"]))
        self.assert_values(report, ((7,), (2,)))
        for version in ("before", "after"):
            with self.subTest(version=version), self.assertRaises(ZeroDivisionError):
                execute(report[version], "f", (0,))

    def test_error(self):
        report, directory = self.compile("f() returns r:int {r=unknown;}", returncode=1)
        self.assertTrue(report["diagnostics"])
        self.assertEqual(list(directory.glob("*.ir")), [])


if __name__ == "__main__":
    unittest.main()
