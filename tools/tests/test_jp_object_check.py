import unittest

from tools.scripts import jp_object_check


class JpObjectCheckTests(unittest.TestCase):
    def test_compare_reports_every_kind_of_difference(self):
        self.assertEqual(
            jp_object_check.compare({"a": "1", "b": "1", "c": "1"},
                                    {"a": "1", "b": "2", "d": "1"}),
            ["changed: b", "not recorded: d", "no longer built: c"])

    def test_every_listed_unit_exists_and_is_shared_with_usa(self):
        work = jp_object_check.jobs()
        self.assertGreater(len(work), 1000)
        for unit, _ in work:
            self.assertTrue(unit.startswith("src/"), unit)
            self.assertTrue((jp_object_check.ROOT / unit).is_file(), unit)


if __name__ == "__main__":
    unittest.main()
