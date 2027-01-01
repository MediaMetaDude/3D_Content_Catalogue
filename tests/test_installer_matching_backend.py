"""Regression tests for the folder-based installer artwork matcher."""
import unittest
import tempfile
import zipfile
from pathlib import Path

from main import MainWindow


class InstallerArtworkMatchingTests(unittest.TestCase):
    def test_matches_daz_product_by_installer_number_without_cms_identity(self):
        product = {
            "id": 10,
            "name": "Lilith 9",
            "store_product_id": "117831",
        }

        match, status = MainWindow.match_installer_archive_to_product(
            "IM00117831-01_Lilith9", [product]
        )

        self.assertEqual(status, "Matched")
        self.assertIs(match, product)

    def test_matches_by_normalized_name_when_product_number_is_missing(self):
        product = {
            "id": 11,
            "name": "Lilith 9",
            "store_product_id": "",
        }

        match, status = MainWindow.match_installer_archive_to_product(
            "IM00117831-01_Lilith9", [product]
        )

        self.assertEqual(status, "Matched")
        self.assertIs(match, product)

    def test_exact_name_breaks_a_duplicate_product_number_tie(self):
        exact = {"id": 12, "name": "Lilith 9", "store_product_id": "117831"}
        other = {"id": 13, "name": "Different Product", "store_product_id": "117831"}

        match, status = MainWindow.match_installer_archive_to_product(
            "IM00117831-01_Lilith9", [other, exact]
        )

        self.assertEqual(status, "Matched")
        self.assertIs(match, exact)

    def test_duplicate_equally_scored_products_are_reported_as_ambiguous(self):
        first = {"id": 14, "name": "Lilith 9", "store_product_id": "117831"}
        second = {"id": 15, "name": "Lilith 9", "store_product_id": "117831"}

        match, status = MainWindow.match_installer_archive_to_product(
            "IM00117831-01_Lilith9", [first, second]
        )

        self.assertIsNone(match)
        self.assertEqual(status, "Ambiguous product match")

    def test_reads_product_and_supplement_metadata_without_extracting_archive(self):
        product_xml = (
            '<Product><ProductName VALUE="Lilith 9"/>'
            '<ProductToken VALUE="117831"/><Vendor VALUE="DAZ 3D"/>'
            '<Artist VALUE="Daz Originals"/><GlobalID VALUE="global-123"/>'
            '</Product>'
        )
        supplement_xml = (
            '<ProductSupplement VERSION="0.1"><ProductName VALUE="Lilith 9."/>'
            '<InstallTypes VALUE="Content"/><ProductTags VALUE="DAZStudio6,DAZStudio4_5"/>'
            '</ProductSupplement>'
        )
        with tempfile.TemporaryDirectory() as folder:
            archive_path = Path(folder) / "IM00117831-01_Lilith9.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("Content/Runtime/Support/Product.dsx", product_xml)
                archive.writestr("Supplement.dsx", supplement_xml)

            metadata = MainWindow.read_installer_archive_metadata(archive_path)

        self.assertEqual(metadata["name"], "Lilith 9")
        self.assertEqual(metadata["store_product_id"], "117831")
        self.assertEqual(metadata["store"], "DAZ 3D")
        self.assertEqual(metadata["creator"], "Daz Originals")
        self.assertEqual(metadata["installer_global_id"], "global-123")
        self.assertTrue(metadata["has_product_metadata"])
        self.assertTrue(metadata["has_supplement_metadata"])
        # Compatibility values in ProductTags are not imported as catalogue user tags.
        self.assertNotIn("tags", metadata)

    def test_supplement_and_installer_filename_are_fallbacks_when_product_dsx_is_absent(self):
        supplement_xml = (
            '<ProductSupplement VERSION="0.1"><ProductName VALUE="Lilith 9."/>'
            '<InstallTypes VALUE="Content"/></ProductSupplement>'
        )
        with tempfile.TemporaryDirectory() as folder:
            archive_path = Path(folder) / "IM00117831-01_Lilith9.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("Supplement.dsx", supplement_xml)

            metadata = MainWindow.read_installer_archive_metadata(archive_path)

        self.assertEqual(metadata["name"], "Lilith 9.")
        self.assertEqual(metadata["store_product_id"], "117831")
        self.assertFalse(metadata["has_product_metadata"])
        self.assertTrue(metadata["has_supplement_metadata"])

    def test_unrecognised_archive_name_is_not_guessed(self):
        match, status = MainWindow.match_installer_archive_to_product(
            "some-random-archive", [
                {"id": 16, "name": "Lilith 9", "store_product_id": "117831"}
            ]
        )

        self.assertIsNone(match)
        self.assertEqual(status, "Unrecognised filename")


if __name__ == "__main__":
    unittest.main()
