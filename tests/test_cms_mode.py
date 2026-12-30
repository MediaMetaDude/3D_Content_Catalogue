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


if __name__ == "__main__":
    unittest.main()
