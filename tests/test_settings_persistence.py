"""Regression tests for independent application and database settings saves."""
import json
import tempfile
import unittest
from pathlib import Path
from types import MethodType, SimpleNamespace
from unittest.mock import patch

import main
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


class FakeLabel:
    def __init__(self):
        self.value = ""

    def setText(self, value):
        self.value = value


class SettingsPersistenceTests(unittest.TestCase):
    def test_collect_settings_falls_back_to_visible_installer_only_label(self):
        window = SimpleNamespace(
            settings={"catalogue_mode": "cms_and_installers"},
            ui=SimpleNamespace(
                themeCombo=FakeCombo("Dark"),
                backendCombo=FakeCombo("SQLite"),
                sqlitePathEdit=FakeField("catalogue.sqlite3"),
                mariaHostEdit=FakeField("localhost"),
                mariaUserEdit=FakeField(""),
                mariaPasswordEdit=FakeField(""),
                mariaDatabaseEdit=FakeField("catalogue"),
                catalogueModeCombo=FakeCombo("Installer files only", None),
            ),
            installerRootEdit=FakeField("D:/Installers"),
        )
        window.maria_port_value = MethodType(lambda self: 3306, window)

        collected = MainWindow.collect_settings(window)

        self.assertEqual(collected["catalogue_mode"], "installer_only")

    def test_save_settings_persists_preferences_but_preserves_database_options(self):
        original_settings = {
            "theme": "Light",
            "catalogue_mode": "cms_and_installers",
            "installer_root": "",
            "backend": "MariaDB",
            "sqlite_path": "old.sqlite3",
            "maria_host": "old-host",
            "maria_port": 3306,
            "maria_user": "old-user",
            "maria_password": "old-password",
            "maria_database": "old-db",
        }
        collected = dict(original_settings)
        collected.update({
            "theme": "Dark",
            "catalogue_mode": "installer_only",
            "installer_root": "D:/Installers",
            "backend": "SQLite",
            "sqlite_path": "unsaved-new.sqlite3",
            "maria_host": "unsaved-host",
        })
        window = SimpleNamespace(
            settings=dict(original_settings),
            ui=SimpleNamespace(statusLabel=FakeLabel()),
            collect_settings=lambda: collected,
            _write_settings_file=MainWindow._write_settings_file,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "settings.json"
            with patch.object(main, "SETTINGS_FILE", settings_path), \
                 patch.object(main.QMessageBox, "information"), \
                 patch.object(main.QMessageBox, "critical"):
                MainWindow.save_settings(window)
            saved = json.loads(settings_path.read_text(encoding="utf-8"))

        self.assertEqual(saved["theme"], "Dark")
        self.assertEqual(saved["catalogue_mode"], "installer_only")
        self.assertEqual(saved["installer_root"], "D:/Installers")
        self.assertEqual(saved["backend"], "MariaDB")
        self.assertEqual(saved["sqlite_path"], "old.sqlite3")
        self.assertEqual(saved["maria_host"], "old-host")

    def test_failed_database_connection_does_not_save_or_replace_live_connection(self):
        old_database = object()
        original_settings = {
            "theme": "Light",
            "catalogue_mode": "cms_and_installers",
            "backend": "SQLite",
            "sqlite_path": "old.sqlite3",
            "maria_host": "localhost",
            "maria_port": 3306,
            "maria_user": "",
            "maria_password": "",
            "maria_database": "catalogue",
        }
        collected = dict(original_settings)
        collected.update({"backend": "MariaDB", "maria_host": "unreachable"})
        window = SimpleNamespace(
            settings=dict(original_settings),
            db=old_database,
            ui=SimpleNamespace(),
            collect_settings=lambda: collected,
            _write_settings_file=lambda settings: self.fail("Must not save after a failed connection"),
        )

        with patch.object(main, "Database", side_effect=RuntimeError("connection refused")), \
             patch.object(main.QMessageBox, "critical"):
            MainWindow.test_connection(window)

        self.assertIs(window.db, old_database)
        self.assertEqual(window.settings, original_settings)


if __name__ == "__main__":
    unittest.main()
