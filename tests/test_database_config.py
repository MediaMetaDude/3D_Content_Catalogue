"""Regression tests for the SQLite-only catalogue database configuration."""
import unittest
from types import SimpleNamespace

from main import MainWindow


class FakeCombo:
    def __init__(self, text, data=None):
        self._text = text
        self._data = data

    def currentText(self):
        return self._text

    def currentData(self):
        return self._data


class FakeField:
    def __init__(self, value=""):
        self._value = value

    def text(self):
        return self._value


class SQLiteConfigurationTests(unittest.TestCase):
    def test_collect_settings_always_uses_sqlite(self):
        window = SimpleNamespace(
            settings={"catalogue_mode": "installer_only", "installer_root": "D:/Installers"},
            ui=SimpleNamespace(
                themeCombo=FakeCombo("Dark"),
                sqlitePathEdit=FakeField("D:/Catalogue/catalogue.sqlite3"),
            ),
            installerRootEdit=FakeField("D:/Installers"),
        )

        settings = MainWindow.collect_settings(window)

        self.assertEqual(settings["backend"], "SQLite")
        self.assertEqual(settings["sqlite_path"], "D:/Catalogue/catalogue.sqlite3")
        self.assertEqual(settings["catalogue_mode"], "installer_only")
        self.assertEqual(settings["installer_root"], "D:/Installers")


if __name__ == "__main__":
    unittest.main()
