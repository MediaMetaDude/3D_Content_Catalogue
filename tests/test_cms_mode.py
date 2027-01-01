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
        # This test isolates CMS-vs-manual status precedence; manifest handling
        # is covered separately by the Product Collection classification tests.
        window._has_dim_manifest = lambda product: True
        product = {
            "cms_guid": "cms-guid-123",
            "name": "Sample Product",
            "store": "DAZ 3D",
            "store_product_id": "123",
        }

        result = MainWindow.installation_status_for_product(window, product)

        self.assertEqual(result, "✓ Installed")



class ProductCollectionClassificationTests(unittest.TestCase):
    def make_window_stub(self, mode):
        window = SimpleNamespace(
            ui=SimpleNamespace(catalogueModeCombo=FakeCombo(mode)),
            db=FakeDb(),
            settings={},
            _installed_cms_names={"sample product"},
        )
        window._catalogue_mode = MethodType(MainWindow._catalogue_mode, window)
        return window

    def test_all_products_retains_records_in_every_mode(self):
        for mode in ("cms_only", "cms_and_installers", "installer_only"):
            with self.subTest(mode=mode):
                window = self.make_window_stub(mode)
                MainWindow.all_products(window)
                self.assertIn("SELECT * FROM products", window.db.sql[0])
                self.assertNotIn("hide_in_cms_mode", window.db.sql[0])

    def test_installer_only_uses_manual_status(self):
        window = self.make_window_stub("installer_only")
        window.get_manual_installation_status = lambda product: 1
        product = {"name": "Sample Product", "cms_guid": "guid", "cms_store_id": "1",
                   "store_product_id": "123"}
        self.assertTrue(MainWindow.product_is_installed_for_collection(window, product))

    def test_cms_only_requires_cms_identity_and_cms_presence(self):
        window = self.make_window_stub("cms_only")
        window.cms_installation_status = lambda name: "✓ Installed"
        window._dim_manifest_numbers = lambda: {"123"}
        window._has_dim_manifest = lambda product: (
            str(product.get("cms_store_id", "")).strip() != "1"
            or MainWindow.numeric_product_id(product.get("store_product_id", "")) in window._dim_manifest_numbers()
        )
        daz_product = {"name": "Sample Product", "cms_guid": "guid", "cms_store_id": "1",
                       "store_product_id": "123"}
        self.assertTrue(MainWindow.product_is_installed_for_collection(window, daz_product))
        no_manifest = dict(daz_product, store_product_id="456")
        self.assertFalse(MainWindow.product_is_installed_for_collection(window, no_manifest))
        no_guid = dict(daz_product, cms_guid="")
        self.assertFalse(MainWindow.product_is_installed_for_collection(window, no_guid))

    def test_combined_mode_uses_manual_status_for_non_cms_products(self):
        window = self.make_window_stub("cms_and_installers")
        window.get_manual_installation_status = lambda product: 1
        product = {"name": "Manual Product", "cms_guid": "", "cms_store_id": "",
                   "store_product_id": "abc"}
        self.assertTrue(MainWindow.product_is_installed_for_collection(window, product))


if __name__ == "__main__":
    unittest.main()
