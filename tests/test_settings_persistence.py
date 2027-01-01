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

    def text(self):
        return self.value


class SettingsPersistenceTests(unittest.TestCase):
    def test_load_settings_migrates_retired_combined_mode_to_cms_only(self):
        with tempfile.TemporaryDirectory() as folder:
            settings_path = Path(folder) / "settings.json"
            settings_path.write_text(
                json.dumps({"catalogue_mode": "cms_and_installers"}),
                encoding="utf-8",
            )
            with patch.object(main, "SETTINGS_FILE", settings_path):
                loaded = MainWindow.load_settings(SimpleNamespace())

        self.assertEqual(loaded["catalogue_mode"], "cms_only")

    def test_collect_settings_preserves_cms_only_mode(self):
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
                catalogueModeCombo=FakeCombo("CMS Only", None),
            ),
            installerRootEdit=FakeField("D:/Installers"),
        )
        window.maria_port_value = MethodType(lambda self: 3306, window)

        collected = MainWindow.collect_settings(window)

        self.assertEqual(collected["catalogue_mode"], "cms_only")

    def test_runtime_catalogue_mode_recognises_cms_only_label(self):
        window = SimpleNamespace(
            settings={"catalogue_mode": "cms_and_installers"},
            ui=SimpleNamespace(catalogueModeCombo=FakeCombo("CMS Only", None)),
        )

        self.assertEqual(MainWindow._catalogue_mode(window), "cms_only")

    def test_installer_artwork_scan_is_independent_of_cms_mode(self):
        class FakeReport:
            def __init__(self):
                self.rows = []

            def setSortingEnabled(self, enabled):
                pass

            def setRowCount(self, count):
                self.rows = []

            def rowCount(self):
                return len(self.rows)

            def insertRow(self, row):
                self.rows.insert(row, [None, None, None, None])

            def setItem(self, row, column, item):
                self.rows[row][column] = item

        class FakeDb:
            def __init__(self, product):
                self.product = product
                self.sql = []
                self.executed = []

            def rows(self, sql, params=()):
                self.sql.append(sql)
                if "FROM products WHERE UPPER(TRIM(name)) <> 'LOCAL USER'" in sql:
                    return [self.product]
                return []

            def execute(self, sql, params=()):
                self.executed.append((sql, params))

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            stem = "IM00117831-01_Lilith9"
            (root / f"{stem}.zip").write_bytes(b"not opened by artwork scan")
            (root / f"{stem}.jpg").write_bytes(b"placeholder image")
            product = {
                "id": 1, "name": "Lilith 9", "store_product_id": "117831",
                "thumbnail_path": "", "detail_image_path": "",
            }
            db = FakeDb(product)
            window = SimpleNamespace(
                settings={"catalogue_mode": "cms_only", "installer_root": str(root)},
                ui=SimpleNamespace(),
                installerRootEdit=FakeField(str(root)),
                installerSummary=FakeLabel(),
                installerReport=FakeReport(),
                db=db,
                save_installer_root=lambda: None,
                refresh_all=lambda: None,
                filename_key=MainWindow.filename_key,
                match_installer_archive_to_product=MainWindow.match_installer_archive_to_product,
                image_pixel_area=lambda image: 0,
            )

            with patch.object(main.QMessageBox, "information"):
                MainWindow.scan_installers(window)

        self.assertTrue(any("UPDATE products SET detail_image_path" in sql for sql, _ in db.executed))
        self.assertIn("No CMS scan", window.installerSummary.value)
        self.assertFalse(any("cms" in sql.casefold() for sql in db.sql))

    def test_installer_product_import_is_available_only_in_installer_files_mode(self):
        window = SimpleNamespace(
            settings={"catalogue_mode": "cms_only"},
            ui=SimpleNamespace(catalogueModeCombo=FakeCombo("CMS Only", "cms_only")),
        )
        window._catalogue_mode = MethodType(MainWindow._catalogue_mode, window)

        result = MainWindow.import_installer_products(window, show_message=False)

        self.assertIn("Select Installer Files", result)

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
                catalogueModeCombo=FakeCombo("Installer files only", 1),
            ),
            installerRootEdit=FakeField("D:/Installers"),
        )
        window.maria_port_value = MethodType(lambda self: 3306, window)

        collected = MainWindow.collect_settings(window)

        self.assertEqual(collected["catalogue_mode"], "installer_only")


    def test_runtime_catalogue_mode_falls_back_to_visible_installer_only_label(self):
        window = SimpleNamespace(
            settings={"catalogue_mode": "cms_and_installers"},
            ui=SimpleNamespace(
                catalogueModeCombo=FakeCombo("Installer files only", 1),
            ),
        )

        self.assertEqual(MainWindow._catalogue_mode(window), "installer_only")

    def test_fill_settings_restores_installer_only_by_visible_label(self):
        class RestoringCombo(FakeCombo):
            def __init__(self, text="", data=None):
                super().__init__(text, data)
                self.index = 0
                self.selected_text = text

            def findData(self, value):
                return -1

            def findText(self, value, flags=None):
                return 1 if value == "Installer Files Only" else 0

            def setCurrentIndex(self, index):
                self.index = index

            def setCurrentText(self, value):
                self.selected_text = value

            def setText(self, value):
                self.selected_text = value

        window = SimpleNamespace(
            settings={
                "theme": "Light",
                "catalogue_mode": "installer_only",
                "backend": "SQLite",
                "sqlite_path": "catalogue.sqlite3",
                "maria_host": "localhost",
                "maria_port": 3306,
            },
            ui=SimpleNamespace(
                themeCombo=RestoringCombo(),
                catalogueModeCombo=RestoringCombo("Installer Files & CMS", "cms_and_installers"),
                backendCombo=RestoringCombo(),
                sqlitePathEdit=RestoringCombo(),
                mariaHostEdit=RestoringCombo(),
                mariaPortSpin=RestoringCombo(),
            ),
        )

        MainWindow.fill_settings(window)

        self.assertEqual(window.ui.catalogueModeCombo.index, 1)

    def test_save_settings_persists_preferences_but_preserves_database_options(self):
        original_settings = {
            "theme": "Light",
            "catalogue_mode": "cms_only",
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
        refresh_calls = []
        window = SimpleNamespace(
            settings=dict(original_settings),
            ui=SimpleNamespace(statusLabel=FakeLabel()),
            collect_settings=lambda: collected,
            _write_settings_file=MainWindow._write_settings_file,
            refresh_all=lambda: refresh_calls.append(True),
            _catalogue_mode=lambda: "installer_only",
            preload_cms_installation_cache=lambda: None,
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
        self.assertEqual(refresh_calls, [True])

    def test_successful_database_connection_saves_database_options_only(self):
        class FakeDatabase:
            def __init__(self, settings):
                self.settings = dict(settings)
                self.closed = False

            def close(self):
                self.closed = True

        old_database = FakeDatabase({})
        original_settings = {
            "theme": "Light",
            "catalogue_mode": "cms_only",
            "installer_root": "D:/OldInstallers",
            "backend": "SQLite",
            "sqlite_path": "old.sqlite3",
            "maria_host": "localhost",
            "maria_port": 3306,
            "maria_user": "",
            "maria_password": "",
            "maria_database": "catalogue",
        }
        collected = dict(original_settings)
        collected.update({
            "theme": "Dark",
            "catalogue_mode": "installer_only",
            "installer_root": "D:/NewInstallers",
            "backend": "MariaDB",
            "maria_host": "new-host",
        })
        persisted = []
        window = SimpleNamespace(
            settings=dict(original_settings),
            db=old_database,
            ui=SimpleNamespace(statusLabel=FakeLabel()),
            collect_settings=lambda: collected,
            _write_settings_file=lambda settings: persisted.append(dict(settings)),
            refresh_all=lambda: None,
            refresh_stores=lambda: None,
            backend_changed=lambda: None,
        )

        with patch.object(main, "Database", FakeDatabase), \
             patch.object(main.QMessageBox, "information"), \
             patch.object(main.QMessageBox, "critical"):
            MainWindow.test_connection(window)

        self.assertEqual(len(persisted), 1)
        self.assertEqual(persisted[0]["backend"], "MariaDB")
        self.assertEqual(persisted[0]["maria_host"], "new-host")
        self.assertEqual(persisted[0]["theme"], "Light")
        self.assertEqual(persisted[0]["catalogue_mode"], "cms_only")
        self.assertEqual(persisted[0]["installer_root"], "D:/OldInstallers")
        self.assertEqual(window.settings, persisted[0])
        self.assertTrue(old_database.closed)

    def test_failed_database_connection_does_not_save_or_replace_live_connection(self):
        old_database = object()
        original_settings = {
            "theme": "Light",
            "catalogue_mode": "cms_only",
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
