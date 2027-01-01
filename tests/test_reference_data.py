"""Regression tests for read-only bundled reference data."""
import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

from reference_data import ReferenceData, ReferenceDataError


class ReferenceDataTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "reference.sqlite3"
        connection = sqlite3.connect(self.db_path)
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

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_loads_categories_and_filters_excluded_tags(self):
        reference = ReferenceData(self.db_path)
        self.assertIn("Environments/Architecture/Interior", reference.categories)
        self.assertIn("External", reference.tags)
        self.assertIn("Hair", reference.tags)
        self.assertNotIn("Web Links", reference.tags)
        self.assertNotIn("Documents", reference.tags)
        self.assertNotIn("preset.duf", reference.tags)

    def test_missing_database_has_recovery_message(self):
        missing = Path(self.temp_dir.name) / "missing.sqlite3"
        with self.assertRaisesRegex(ReferenceDataError, "Restore data/reference.sqlite3"):
            ReferenceData(missing)

    def test_loading_reference_data_does_not_modify_database(self):
        before = hashlib.sha256(self.db_path.read_bytes()).hexdigest()
        ReferenceData(self.db_path)
        after = hashlib.sha256(self.db_path.read_bytes()).hexdigest()
        self.assertEqual(before, after)

    def test_corrupt_database_is_rejected_with_recovery_message(self):
        self.db_path.write_bytes(b"not a SQLite database")
        with self.assertRaisesRegex(ReferenceDataError, "could not be read or validated"):
            ReferenceData(self.db_path)

    def test_unsupported_schema_is_rejected(self):
        connection = sqlite3.connect(self.db_path)
        connection.execute(
            "UPDATE reference_metadata SET value='999' WHERE key='schema_version'"
        )
        connection.commit()
        connection.close()
        with self.assertRaisesRegex(ReferenceDataError, "unsupported schema version"):
            ReferenceData(self.db_path)


if __name__ == "__main__":
    unittest.main()
