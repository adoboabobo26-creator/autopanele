"""Run with python test_surinkimas.py. A build that lost modules must be reported, not released (2026-12-22)."""
import logging
import unittest
import build_exe as B


class MissingModulesTest(unittest.TestCase):
    def warn(self, text, *args):
        log = logging.Logger("PyInstaller.test")
        handler = B.MissingModules()
        log.addHandler(handler)
        log.warning(text, *args)
        return handler.names

    def test_module_that_exists_but_was_not_packed(self):
        self.assertEqual(self.warn('Hidden import "%s" not found!', "ctypes._layout"), ["ctypes._layout"])

    def test_module_that_really_does_not_exist_is_normal(self):
        self.assertEqual(self.warn('Hidden import "%s" not found!', "no_such_module_x"), [])
        self.assertEqual(self.warn('Hidden import "%s" not found!', "no_such_package.x"), [])

    def test_other_warnings(self):
        self.assertEqual(self.warn("Library not found"), [])


if __name__ == "__main__":
    unittest.main()
