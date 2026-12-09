import ast
import re
import string
import unittest
from pathlib import Path

from avocontrol_win import i18n

SRC = Path(__file__).resolve().parents[1] / "avocontrol_win"


def fields(text):
    return sorted(f for _l, f, _s, _c in string.Formatter().parse(text) if f)


def marked_strings():
    found = set()
    for path in SRC.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("_", "N_"):
                if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    found.add(node.args[0].value)
    return found


class I18nTest(unittest.TestCase):
    def test_placeholders_match(self):
        for de, en in i18n.EN.items():
            self.assertEqual(fields(de), fields(en), de)

    def test_every_marked_string_is_translated(self):
        same = {"Turbo", "Eco", "Standard", "Auto", "Info", "Panel Overdrive", "CPU-Boost"}
        missing = [s for s in marked_strings() if s not in i18n.EN and s not in same]
        self.assertEqual(missing, [])

    def test_english_and_german(self):
        i18n.set_language("en")
        self.assertEqual(i18n._("Leise"), "Silent")
        i18n.set_language("de")
        self.assertEqual(i18n._("Leise"), "Leise")
        i18n.set_language("en")


if __name__ == "__main__":
    unittest.main()
