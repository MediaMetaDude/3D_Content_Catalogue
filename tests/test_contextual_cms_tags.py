"""Regression tests for context-aware CMS tag assignment."""
import tempfile
import unittest
from pathlib import Path

from metadata_store import MetadataStore


class ContextualCmsTagTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = MetadataStore(Path(self.temp_dir.name) / "metadata.sqlite3")
        # Keep these tests independent of changes to the approved vocabulary.
        self.store._allowed_tags = {"external": "External", "hair": "Hair"}

    def tearDown(self):
        self.store.close()
        self.temp_dir.cleanup()

    def test_external_is_suppressed_for_anatomy_file_context(self):
        tags = self.store._filter_contextual_cms_keywords(
            ["External", "Hair"],
            product_name="Golden Palace",
            category_paths=["Characters/Anatomy"],
            content_paths=[{"path": "People/Genesis 8 Male/Anatomy", "filename": "preset.duf"}],
            keyword_contexts=[
                {"path": "People/Genesis 8 Male/Anatomy", "filename": "preset.duf",
                 "keyword": "External", "is_vendor": True}
            ],
        )
        self.assertEqual(tags, ["Hair"])

    def test_external_is_kept_for_environment_building_context(self):
        tags = self.store._filter_contextual_cms_keywords(
            ["External"],
            product_name="Old Stone Building",
            category_paths=["Environments/Buildings"],
            content_paths=[{"path": "Environments/Buildings/Exterior", "filename": "building.duf"}],
            keyword_contexts=[
                {"path": "Environments/Buildings/Exterior", "filename": "building.duf",
                 "keyword": "External", "is_vendor": True}
            ],
        )
        self.assertEqual(tags, ["External"])

    def test_default_and_filename_extensions_are_never_tags(self):
        tags = self.store._filter_cms_keywords(
            ["Default", ".duf", "preset.pz2", "Hair"]
        )
        self.assertEqual(tags, ["Hair"])


if __name__ == "__main__":
    unittest.main()
