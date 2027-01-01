"""Regression tests for database connection configuration validation."""
import unittest

from main import _validate_mariadb_port


class MariaDBPortValidationTests(unittest.TestCase):
    def test_accepts_valid_port_values(self):
        self.assertEqual(_validate_mariadb_port(3306), 3306)
        self.assertEqual(_validate_mariadb_port("3306"), 3306)
        self.assertEqual(_validate_mariadb_port(1), 1)
        self.assertEqual(_validate_mariadb_port(65535), 65535)

    def test_rejects_invalid_port_values(self):
        for value in (0, 65536, "not-a-port", None, 3306.5, True):
            with self.subTest(value=value):
                with self.assertRaisesRegex(
                    ValueError, "between 1 and 65535"
                ):
                    _validate_mariadb_port(value)


if __name__ == "__main__":
    unittest.main()
