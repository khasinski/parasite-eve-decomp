import unittest

from tools.scripts import run_tests


class RunTestsVerdictTests(unittest.TestCase):
    def test_list_comments_and_blanks(self):
        self.assertEqual(run_tests.stale_modules("# why\n\ntest_a  # note\ntest_b\n"),
                         {"test_a", "test_b"})

    def test_only_unlisted_failures_and_listed_passes_count(self):
        self.assertEqual(run_tests.verdict({"a", "b"}, {"b", "c"}, {"a", "b", "c", "d"}),
                         (["a"], ["c"]))

    def test_listed_module_that_did_not_run_is_not_reported(self):
        self.assertEqual(run_tests.verdict(set(), {"c"}, {"a"}), ([], []))


if __name__ == "__main__":
    unittest.main()
