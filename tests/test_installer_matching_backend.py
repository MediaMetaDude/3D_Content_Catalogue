"""Regression tests for the folder-based installer artwork matcher."""
import unittest
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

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

    def test_non_im_prefix_uses_parsed_product_number_as_fallback(self):
        with tempfile.TemporaryDirectory() as folder:
            archive_path = Path(folder) / "RO00117831-01_Lilith9.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("Content/Runtime/Support/Other.dsx", "<Product/>")

            metadata = MainWindow.read_installer_archive_metadata(archive_path)

        self.assertEqual(metadata["name"], "Lilith9")
        self.assertEqual(metadata["store_product_id"], "117831")

    def test_installer_import_creates_catalogue_record_without_cms_identity(self):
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
            def __init__(self):
                self.sql = []
                self.executed = []

            def rows(self, sql, params=()):
                self.sql.append(sql)
                if "SELECT id, name, store, store_product_id, store_prefix, creator" in sql:
                    return []
                if sql == "SELECT name, prefix FROM stores":
                    return [{"name": "DAZ 3D", "prefix": "DAZ"}]
                if "SELECT id FROM products ORDER BY id DESC LIMIT 1" in sql:
                    return [{"id": 21}]
                if "SELECT id FROM archives WHERE product_id=?" in sql:
                    return []
                return []

            def execute(self, sql, params=()):
                self.executed.append((sql, params))

        product_xml = (
            '<Product><ProductName VALUE="Lilith 9"/>'
            '<ProductToken VALUE="117831"/><Vendor VALUE="DAZ 3D"/>'
            '<Artist VALUE="Daz Originals"/><GlobalID VALUE="global-123"/>'
            '</Product>'
        )
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive_path = root / "IM00117831-01_Lilith9.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("Content/Runtime/Support/Product.dsx", product_xml)

            db = FakeDb()
            window = SimpleNamespace(
                settings={"catalogue_mode": "installer_only", "installer_root": str(root)},
                ui=SimpleNamespace(),
                installerSummary=type("Summary", (), {"setText": lambda self, value: None})(),
                installerReport=FakeReport(),
                db=db,
                _catalogue_mode=lambda: "installer_only",
                filename_key=MainWindow.filename_key,
                numeric_product_id=MainWindow.numeric_product_id,
                read_installer_archive_metadata=MainWindow.read_installer_archive_metadata,
                _installer_type_for_product=lambda product_id: None,
                refresh_all=lambda: None,
                refresh_stores=lambda: None,
            )

            summary = MainWindow.import_installer_products(
                window, root=root, show_message=False
            )

        insert = next(
            (params for sql, params in db.executed if sql.startswith("INSERT INTO products")),
            None,
        )
        self.assertIsNotNone(insert)
        self.assertEqual(insert[0], "Lilith 9")
        self.assertEqual(insert[2], "DAZ 3D")
        self.assertEqual(insert[3], "117831")
        self.assertEqual(insert[10], "")
        self.assertIn("new products: 1", summary)
        self.assertTrue(any("INSERT INTO archives" in sql for sql, _ in db.executed))
        self.assertFalse(any("cms" in sql.casefold() for sql in db.sql))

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
