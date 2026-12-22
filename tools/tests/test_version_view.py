import unittest

from tools.scripts.version_view import usa_view


class UsaViewTests(unittest.TestCase):
    def test_keeps_only_the_usa_side_and_the_line_count(self):
        text = ("a\n#ifdef VERSION_JP\njp {\n#if X\njp2\n#else\njp3\n#endif\n#else\nusa\n#endif\n"
                "#ifndef VERSION_JP\nusa2\n#endif\n#ifdef OTHER\nb\n#else\nc\n#endif")
        view = usa_view(text)
        self.assertEqual(view.count("\n"), text.count("\n"))
        self.assertEqual([line for line in view.split("\n") if line],
                         ["a", "usa", "usa2", "#ifdef OTHER", "b", "#else", "c", "#endif"])


if __name__ == "__main__":
    unittest.main()
