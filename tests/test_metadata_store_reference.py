"""Regression tests for MetadataStore reference-data startup safety."""
import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import reference_data
from metadata_store import MetadataStore
from reference_data import ReferenceDataError


def create_reference_database(path):
    connection = sqlite3.connect(path)
    connection.executescript("""
        CREATE TABLE reference_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE reference_categories (path TEXT PRIMARY KEY);
        CREATE TABLE reference_tags (tag TEXT PRIMARY KEY COLLATE NOCASE);
        INSERT INTO reference_metadata VALUES ('schema_version', '1');
        INSERT INTO reference_metadata VALUES ('reference_data_version', '1');
        INSERT INTO reference_categories VALUES ('Environments/Architecture/Interior');
        INSERT INTO reference_categories VALUES ('Accessories/Head');
        INSERT INTO reference_tags VALUES ('External');
        INSERT INTO reference_tags VALUES ('Hair');
        INSERT INTO reference_tags VALUES ('Web Links');
        INSERT INTO reference_tags VALUES ('Documents');
        INSERT INTO reference_tags VALUES ('preset.duf');
    """)
    connection.commit()
    connection.close()


class MetadataStoreReferenceSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.reference_path = self.root / "reference.sqlite3"
        self.metadata_path = self.root / "metadata.sqlite3"
        create_reference_database(self.reference_path)
        self.reference_path_patch = patch.object(
            reference_data, "REFERENCE_DB_PATH", self.reference_path
        )
        self.reference_path_patch.start()
        self.addCleanup(self.reference_path_patch.stop)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_missing_reference_database_does_not_create_metadata_database(self):
        self.reference_path.unlink()

        with self.assertRaises(ReferenceDataError):
            MetadataStore(self.metadata_path)

        self.assertFalse(
            self.metadata_path.exists(),
            "Writable metadata DB must not be created when reference data is missing.",
        )

    def test_invalid_reference_database_does_not_modify_existing_metadata(self):
        store = MetadataStore(self.metadata_path)
        store.add_user_tag("daz:sample", "My Personal Tag")
        store.close()
        before = hashlib.sha256(self.metadata_path.read_bytes()).hexdigest()

        self.reference_path.write_bytes(b"not a SQLite database")

        with self.assertRaises(ReferenceDataError):
            MetadataStore(self.metadata_path)

        after = hashlib.sha256(self.metadata_path.read_bytes()).hexdigest()
        self.assertEqual(before, after)

        connection = sqlite3.connect(self.metadata_path)
        try:
            rows = connection.execute(
                "SELECT tag FROM user_tags WHERE product_key='daz:sample'"
            ).fetchall()
            self.assertEqual(rows, [("My Personal Tag",)])
        finally:
            connection.close()

    def test_reference_refresh_preserves_user_tags_and_filters_legacy_cms_values(self):
        store = MetadataStore(self.metadata_path)
        store.replace_cms_metadata(
            "daz:sample",
            product_name="Sample Product",
            creator="Sample Creator",
            category_paths=["Environments/Architecture/Interior"],
            keywords=["Hair"],
        )
        store.add_user_tag("daz:sample", "My Personal Tag")
        store.close()

        # Simulate older stored CMS data that predates the current allowlists.
        connection = sqlite3.connect(self.metadata_path)
        connection.execute(
            "INSERT INTO tag_vocabulary (tag, source) VALUES ('Legacy Tag', 'Old source')"
        )
        connection.execute(
            "INSERT INTO cms_keywords (product_key, keyword) VALUES ('daz:sample', 'Web Links')"
        )
        connection.execute(
            "INSERT INTO cms_keywords (product_key, keyword) VALUES ('daz:sample', 'preset.duf')"
        )
        connection.execute(
            "INSERT INTO cms_category_paths (product_key, category_path) "
            "VALUES ('daz:sample', 'Not/An/Approved/Category')"
        )
        connection.commit()
        connection.close()

        store = MetadataStore(self.metadata_path)
        try:
            metadata = store.get_product_metadata("daz:sample")
            self.assertEqual(metadata["user_tags"], ["My Personal Tag"])
            self.assertEqual(metadata["cms_keywords"], ["Hair"])
            self.assertEqual(
                metadata["category_paths"], ["Environments/Architecture/Interior"]
            )
            vocabulary = {tag.casefold() for tag in store.get_tag_vocabulary()}
            self.assertNotIn("legacy tag", vocabulary)
            self.assertNotIn("web links", vocabulary)
            self.assertNotIn("preset.duf", vocabulary)
        finally:
            store.close()


    def test_manual_vocabulary_survives_reopen_while_legacy_vocabulary_is_removed(self):
        store = MetadataStore(self.metadata_path)
        store.add_vocabulary_tags(["My Custom Tag"])
        store.close()

        connection = sqlite3.connect(self.metadata_path)
        connection.execute(
            "INSERT INTO tag_vocabulary (tag, source) VALUES ('Legacy Tag', 'Old source')"
        )
        connection.commit()
        connection.close()

        store = MetadataStore(self.metadata_path)
        try:
            vocabulary = {tag.casefold() for tag in store.get_tag_vocabulary()}
            self.assertIn("my custom tag", vocabulary)
            self.assertNotIn("legacy tag", vocabulary)
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
