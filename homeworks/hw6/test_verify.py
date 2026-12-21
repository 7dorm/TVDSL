"""Finite-check regressions for the four HW6 Funny programs."""

import unittest
from verify import Program, run_checks


class HomeworkTests(unittest.TestCase):
    def setUp(self):
        self.program = Program()

    def test_examples_are_type_checked(self):
        self.assertEqual(set(self.program.functions), {"absolute", "sort_pair", "sum_to", "divide"})

    def test_absolute_both_signs_and_zero(self):
        for x in (-100, -1, 0, 1, 100):
            with self.subTest(x=x): self.assertEqual(self.program.call("absolute", x), abs(x))

    def test_absolute_rejects_min(self):
        with self.assertRaisesRegex(ValueError, "requires is false"):
            self.program.call("absolute", -(2**31))

    def test_sort_pair_both_branches(self):
        self.assertEqual(self.program.call("sort_pair", 2, 5), (2, 5))
        self.assertEqual(self.program.call("sort_pair", 5, 2), (2, 5))

    def test_sort_pair_equal_and_int_edges(self):
        self.assertEqual(self.program.call("sort_pair", 4, 4), (4, 4))
        self.assertEqual(self.program.call("sort_pair", -(2**31), 2**31-1), (-(2**31), 2**31-1))

    def test_sum_zero_iterations(self):
        self.assertEqual(self.program.call("sum_to", 0), 0)

    def test_sum_examples(self):
        for n in (1, 5, 100, 46340):
            with self.subTest(n=n): self.assertEqual(self.program.call("sum_to", n), n*(n+1)//2)

    def test_sum_rejects_below_domain(self):
        with self.assertRaisesRegex(ValueError, "requires is false"): self.program.call("sum_to", -1)

    def test_sum_rejects_overflow_domain(self):
        with self.assertRaisesRegex(ValueError, "requires is false"): self.program.call("sum_to", 46341)

    def test_divide_sample(self):
        self.assertEqual(self.program.call("divide", 17, 5), (3, 2))

    def test_divide_zero_iterations(self):
        self.assertEqual(self.program.call("divide", 2, 5), (0, 2))

    def test_divide_exact_multiple(self):
        self.assertEqual(self.program.call("divide", 10, 5), (2, 0))

    def test_divide_by_one(self):
        self.assertEqual(self.program.call("divide", 7, 1), (7, 0))

    def test_divide_rejects_invalid_domain(self):
        for args in ((-1, 2), (10, 0), (10, -1)):
            with self.subTest(args=args):
                with self.assertRaisesRegex(ValueError, "requires is false"):
                    self.program.call("divide", *args)

    def test_finite_regression_batch(self):
        checked, rejected = run_checks()
        self.assertEqual((checked, rejected), (3330, 6))


if __name__ == "__main__":
    unittest.main(verbosity=2)
