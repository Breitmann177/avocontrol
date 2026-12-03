"""Language selection and translation catalog (no hardware access, no GUI)."""
import ast
import os
import string
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from avocontrol import i18n  # noqa: E402

PKG = ROOT / "avocontrol"
HELPER = ROOT / "helper" / "avocontrol-helper"


def literal_calls(path, names):
    """German source strings passed as literals to _(), N_() or T()."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in names
                and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            found.append((node.args[0].value, node.lineno))
    return found


def fields(text):
    return sorted(f for _, f, _, _ in string.Formatter().parse(text) if f is not None)


def load_helper():
    import importlib.util
    loader = SourceFileLoader("ghelper_helper", str(HELPER))
    spec = importlib.util.spec_from_loader("ghelper_helper", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class Detection(unittest.TestCase):
    def test_german_locales(self):
        for value in ("de", "de_DE.UTF-8", "de_AT.UTF-8", "de_CH.utf8", "de_LU", "de_DE@euro"):
            self.assertEqual(i18n.detect_system_language({"LANG": value}), "de", value)

    def test_english_locales(self):
        for value in ("en", "en_US.UTF-8", "en_GB.UTF-8", "en_IE"):
            self.assertEqual(i18n.detect_system_language({"LANG": value}), "en", value)

    def test_unknown_missing_or_c_falls_back_to_english(self):
        for env in ({}, {"LANG": ""}, {"LANG": "C"}, {"LANG": "POSIX"}, {"LANG": "C.UTF-8"},
                    {"LANG": "tr_TR.UTF-8"}, {"LANG": "fr_FR.UTF-8"}, {"LANG": "xx"}):
            self.assertEqual(i18n.detect_system_language(env), "en", env)

    def test_precedence(self):
        self.assertEqual(i18n.detect_system_language({"LC_ALL": "en_US.UTF-8", "LANG": "de_DE.UTF-8"}), "en")
        self.assertEqual(i18n.detect_system_language({"LC_MESSAGES": "de_DE.UTF-8", "LANG": "en_US.UTF-8"}), "de")
        self.assertEqual(i18n.detect_system_language({"LANG": "en_US.UTF-8", "LANGUAGE": "de:en"}), "de")
        # LANGUAGE is ignored for the C locale (GNU gettext behaviour)
        self.assertEqual(i18n.detect_system_language({"LANG": "C", "LANGUAGE": "de"}), "en")

    def test_manual_choice_overrides_system(self):
        self.assertEqual(i18n.resolve("en", {"LANG": "de_DE.UTF-8"}), "en")
        self.assertEqual(i18n.resolve("de", {"LANG": "en_US.UTF-8"}), "de")
        self.assertEqual(i18n.resolve("auto", {"LANG": "de_DE.UTF-8"}), "de")
        self.assertEqual(i18n.resolve("garbage", {"LANG": "de_DE.UTF-8"}), "de")

    def test_translation_and_numbers(self):
        i18n.set_language("de")
        self.assertEqual(i18n._("Leistungsmodus"), "Leistungsmodus")
        self.assertEqual(i18n.number(12.5), "12,5")
        i18n.set_language("en")
        self.assertEqual(i18n._("Leistungsmodus"), "Performance mode")
        self.assertEqual(i18n.number(12.5), "12.5")
        self.assertEqual(i18n._("Ladebegrenzung: {percent}%").format(percent=80), "Charge limit: 80%")


class Catalog(unittest.TestCase):
    def test_every_ui_string_has_an_english_translation(self):
        missing = []
        for path in sorted(PKG.glob("*.py")):
            for text, line in literal_calls(path, {"_", "N_"}):
                if text not in i18n.EN:
                    missing.append(f"{path.name}:{line}: {text!r}")
        self.assertEqual(missing, [], "missing English translations")

    def test_placeholders_match(self):
        wrong = [k for k, v in i18n.EN.items() if fields(k) != fields(v)]
        self.assertEqual(wrong, [])

    def test_value_tables_are_translated(self):
        from avocontrol.config import HYSTERESIS
        values = list(HYSTERESIS) + ["Aus", "Dunkel", "Mittel", "Hell"]
        self.assertEqual([v for v in values if v not in i18n.EN], [])

    def test_no_unused_catalog_entries(self):
        used = set()
        for path in PKG.glob("*.py"):
            used |= {t for t, _ in literal_calls(path, {"_", "N_"})}
        used |= {"Niedrig", "Mittel", "Hoch", "Aus", "Dunkel", "Hell"}   # HYSTERESIS / SLASH_BRIGHTNESS keys
        self.assertEqual(sorted(set(i18n.EN) - used), [])

    def test_no_untranslated_german_ui_literals(self):
        """Any string with German special characters must be a translation key, a comment or a docstring."""
        offenders = []
        for path in sorted(PKG.glob("*.py")):
            if path.name == "i18n.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            allowed = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("_", "N_"):
                    allowed |= {id(a) for a in node.args}
                if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body \
                        and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant):
                    allowed.add(id(node.body[0].value))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in allowed \
                        and any(c in node.value for c in "äöüÄÖÜß"):
                    offenders.append(f"{path.name}:{node.lineno}: {node.value[:60]!r}")
        # Config values that are stored identifiers (displayed through the catalog):
        known = {"config.py", "hardware.py"}
        offenders = [o for o in offenders if o.split(":")[0] not in known]
        self.assertEqual(offenders, [])


class LanguageSwitch(unittest.TestCase):
    def _ctl(self, stored):
        from avocontrol import controller
        fake = mock.Mock()
        data = {"language": stored}
        fake.cfg.__getitem__ = lambda _s, k: data[k]
        fake.cfg.__setitem__ = lambda _s, k, v: data.__setitem__(k, v)
        return controller.Controller, fake, data

    def test_restart_prompt_only_when_the_visible_language_changes(self):
        cls, fake, data = self._ctl("auto")
        with mock.patch.dict(os.environ, {"LANG": "de_DE.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""}):
            self.assertTrue(cls.set_language(fake, "de"))      # auto(de) -> de: same text, no restart
            fake.ask_restart_app.assert_not_called()
            self.assertEqual(data["language"], "de")
            self.assertTrue(cls.set_language(fake, "en"))
            fake.ask_restart_app.assert_called_once()
            self.assertFalse(cls.set_language(fake, "en"))     # unchanged
            self.assertFalse(cls.set_language(fake, "fr"))     # invalid
            self.assertTrue(cls.set_language(fake, "auto"))    # back to automatic
            self.assertEqual(data["language"], "auto")


class Persistence(unittest.TestCase):
    def test_language_survives_restart_and_can_return_to_auto(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}):
                import importlib
                import avocontrol.config as config
                config = importlib.reload(config)
                self.assertEqual(config.stored_language(), "auto")      # no file yet
                cfg = config.Config()
                self.assertEqual(cfg["language"], "auto")
                cfg["language"] = "en"
                self.assertEqual(config.Config()["language"], "en")      # "restart"
                self.assertEqual(config.stored_language(), "en")
                cfg["language"] = "de"
                self.assertEqual(config.stored_language(), "de")
                cfg["language"] = "auto"
                self.assertEqual(config.Config()["language"], "auto")

    def test_old_config_without_language_keeps_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "avocontrol"
            d.mkdir()
            (d / "config.json").write_text('{"current_mode": "turbo", "dim": 70, "kbd": {"color": "zzz"}}')
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}):
                import importlib
                import avocontrol.config as config
                config = importlib.reload(config)
                cfg = config.Config()
                self.assertEqual(cfg["current_mode"], "turbo")
                self.assertEqual(cfg["dim"], 70)
                self.assertEqual(cfg["language"], "auto")
                self.assertEqual(cfg["kbd"]["color"], "#ffffff")   # invalid colour repaired

    def test_invalid_language_value_is_reset_to_auto(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "avocontrol"
            d.mkdir()
            (d / "config.json").write_text('{"language": "fr"}')
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}):
                import importlib
                import avocontrol.config as config
                config = importlib.reload(config)
                self.assertEqual(config.stored_language(), "auto")
                self.assertEqual(config.Config()["language"], "auto")


class ModeNames(unittest.TestCase):
    def _name(self, stored):
        from avocontrol import controller
        fake = mock.Mock()
        fake.cfg.mode_by_id.return_value = {"name": stored}
        fake.cfg.__getitem__ = lambda _s, _k: "quiet"
        return controller.Controller.mode_name(fake, "quiet")

    def test_builtin_and_custom_names_follow_the_language(self):
        i18n.set_language("en")
        self.assertEqual(self._name("Leise"), "Silent")
        self.assertEqual(self._name("Benutzerdefiniert 2"), "Custom 2")
        self.assertEqual(self._name("Mein Profil"), "Mein Profil")   # user text unchanged
        i18n.set_language("de")
        self.assertEqual(self._name("Ausbalanciert"), "Ausbalanciert")
        self.assertEqual(self._name("Benutzerdefiniert 2"), "Benutzerdefiniert 2")


class Helper(unittest.TestCase):
    def setUp(self):
        self.h = load_helper()

    def test_helper_catalog_complete_and_consistent(self):
        texts = literal_calls(HELPER, {"T"})
        self.assertGreater(len(texts), 50)
        self.assertEqual([t for t, _ in texts if t not in self.h.EN], [])
        self.assertEqual([k for k, v in self.h.EN.items() if fields(k) != fields(v)], [])

    def _run(self, payload):
        import io
        from contextlib import redirect_stdout
        out = io.StringIO()
        with mock.patch.object(self.h.os, "geteuid", return_value=0), \
                mock.patch.object(self.h.sys, "stdin", io.StringIO(payload)), redirect_stdout(out):
            rc = self.h.main()
        import json
        return rc, json.loads(out.getvalue())

    def test_language_from_request(self):
        rc, data = self._run('{"lang": "de", "ops": [{"op": "nope"}]}')
        self.assertEqual(data["results"][0]["msg"], "unbekannte Operation")
        rc, data = self._run('{"lang": "en", "ops": [{"op": "nope"}]}')
        self.assertEqual(data["results"][0]["msg"], "unknown operation")
        rc, data = self._run('{"ops": [{"op": "nope"}]}')           # missing -> English
        self.assertEqual(data["results"][0]["msg"], "unknown operation")

    def test_malformed_requests_do_not_crash(self):
        for payload in ("[]", '"x"', "{bad", '{"ops": "x"}', '{"ops": [1, [2], {"op": ["x"]}]}',
                        '{"ops": [' + ",".join(['{"op": "nope"}'] * 65) + "]}"):
            rc, data = self._run(payload)
            self.assertIn(rc, (0, 2))
            self.assertTrue("error" in data or "results" in data)

    def test_value_checks(self):
        self.h.LANG = "en"
        self.assertEqual(self.h._int("42", 0, 100, "x"), 42)
        for bad in (None, "abc", 101, -1, float("inf")):
            with self.assertRaises(self.h.OpError):
                self.h._int(bad, 0, 100, "Ladelimit")
        with self.assertRaises(self.h.OpError) as ctx:
            self.h._int(5, 20, 100, "Ladelimit")
        self.assertIn("charge limit", str(ctx.exception))

    def test_disallowed_operations_are_rejected_before_hardware_access(self):
        self.h.LANG = "en"
        with self.assertRaises(self.h.OpError):
            self.h.op_armoury({"name": "gpu_mux_mode", "value": 0})     # MUX deliberately not allowed
        with self.assertRaises(self.h.OpError):
            self.h.op_service({"name": "sshd", "action": "stop"})
        with self.assertRaises(self.h.OpError):
            self.h.op_epp({"value": "; rm -rf /"})
        with self.assertRaises(self.h.OpError):
            self.h.op_platform_profile({"value": "../../x"})


if __name__ == "__main__":
    unittest.main()
