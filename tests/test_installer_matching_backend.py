"""Regression tests for the folder-based installer artwork matcher."""
import unittest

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
