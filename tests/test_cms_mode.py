"""Regression tests for catalogue-mode boundaries around DAZ CMS access."""
import unittest
from types import MethodType, SimpleNamespace

from main import MainWindow


class FakeCombo:
    def __init__(self, value):
        self.value = value

    def currentData(self):
        return self.value


class FakeLabel:
    def __init__(self):
        self.text = ""

    def setText(self, value):
        self.text = value


class FakeDb:
    def __init__(self):
        self.sql = []
        self.params = []

    def rows(self, sql, params=()):
        self.sql.append(sql)
        self.params.append(params)
        return []


class InstallerOnlyCmsBoundaryTests(unittest.TestCase):
    def make_window_stub(self):
        window = SimpleNamespace(
            ui=SimpleNamespace(
                catalogueModeCombo=FakeCombo("installer_only"),
                statusLabel=FakeLabel(),
            ),
            settings={"catalogue_mode": "cms_and_installers"},
            _cms_installation_cache_loading=False,
            _installed_cms_names={"stale cached name"},
        )
        window._catalogue_mode = MethodType(MainWindow._catalogue_mode, window)
        return window

    def test_startup_preload_skips_cms_in_installer_only_mode(self):
        window = self.make_window_stub()

        MainWindow.preload_cms_installation_cache(window)

        self.assertIsNone(window._installed_cms_names)
        self.assertFalse(window._cms_installation_cache_loading)

    def test_installation_status_does_not_connect_to_cms_in_installer_only_mode(self):
        window = self.make_window_stub()

        result = MainWindow.cms_installation_status(window, "Sample Product")

        self.assertEqual(result, "Unavailable in Installer-only mode")

    def test_manual_installation_status_refresh_is_skipped_in_installer_only_mode(self):
        window = self.make_window_stub()

        MainWindow.refresh_installation_status(window)

        self.assertIsNone(window._installed_cms_names)
        self.assertIn("unavailable in Installer-only mode", window.ui.statusLabel.text)

    def test_cms_only_status_ignores_saved_manual_installation_choice(self):
        window = self.make_window_stub()
        window.ui.catalogueModeCombo.value = "cms_only"
        window.get_manual_installation_status = lambda product: self.fail(
            "CMS Only must not consult the saved manual status"
        )
        window.cms_installation_status = lambda product_name: "✓ Installed"
        product = {
            "cms_guid": "cms-guid-123",
            "name": "Sample Product",
            "store": "DAZ 3D",
            "store_product_id": "123",
        }

        result = MainWindow.installation_status_for_product(window, product)

        self.assertEqual(result, "✓ Installed")



class CmsOnlyVisibilityTests(unittest.TestCase):
    def make_window_stub(self, mode):
        window = SimpleNamespace(
            ui=SimpleNamespace(catalogueModeCombo=FakeCombo(mode)),
            db=FakeDb(),
        )
        window._catalogue_mode = MethodType(MainWindow._catalogue_mode, window)
        return window

    def test_cms_only_catalogue_query_excludes_persistently_hidden_products(self):
        window = self.make_window_stub("cms_only")

        MainWindow.all_products(window)

        self.assertIn("COALESCE(hide_in_cms_mode, 0)=0", window.db.sql[0])

    def test_combined_mode_does_not_filter_hidden_flag(self):
        window = self.make_window_stub("cms_and_installers")

        MainWindow.all_products(window)

        self.assertNotIn("hide_in_cms_mode", window.db.sql[0])

    def test_installer_only_mode_does_not_filter_hidden_flag(self):
        window = self.make_window_stub("installer_only")

        MainWindow.all_products(window)

        self.assertNotIn("hide_in_cms_mode", window.db.sql[0])


if __name__ == "__main__":
    unittest.main()
