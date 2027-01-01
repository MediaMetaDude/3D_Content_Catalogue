"""Read-only access to the application's bundled reference database."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path


class ReferenceDataError(RuntimeError):
    """Raised when the bundled reference database is missing or invalid."""


REFERENCE_SCHEMA_VERSION = "1"
REFERENCE_DB_PATH = Path(__file__).resolve().parent / "data" / "reference.sqlite3"


def load_reference_data(path: str | Path | None = None) -> "ReferenceData":
    """Open, validate, and load reference data without modifying the database."""
    return ReferenceData(path or REFERENCE_DB_PATH)


class ReferenceData:
    """Validated, in-memory copy of the bundled read-only reference datasets."""

    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser().resolve()
        if not self.path.is_file():
            raise ReferenceDataError(
                f"The catalogue reference database is missing:\n{self.path}\n\n"
                "Restore data/reference.sqlite3 from the application installation or backup. "
                "The application has not changed your catalogue metadata."
            )

        connection = None
        try:
            connection = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)
            connection.row_factory = sqlite3.Row
            tables = {
                row["name"]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            required_tables = {
                "reference_metadata",
                "reference_categories",
                "reference_tags",
            }
            missing_tables = required_tables - tables
            if missing_tables:
                raise ReferenceDataError(
                    "The catalogue reference database is incomplete. Missing table(s): "
                    + ", ".join(sorted(missing_tables))
                    + f".\nDatabase: {self.path}"
                )

            metadata = {
                str(row["key"]): str(row["value"])
                for row in connection.execute(
                    "SELECT key, value FROM reference_metadata"
                )
            }
            schema_version = metadata.get("schema_version")
            if schema_version != REFERENCE_SCHEMA_VERSION:
                raise ReferenceDataError(
                    "The catalogue reference database has an unsupported schema version "
                    f"({schema_version!r}; expected {REFERENCE_SCHEMA_VERSION}).\n"
                    "Restore a compatible reference.sqlite3 from the application installation."
                )

            categories = [
                str(row["path"]).strip()
                for row in connection.execute(
                    "SELECT path FROM reference_categories ORDER BY rowid"
                )
                if str(row["path"] or "").strip()
            ]
            raw_tags = [
                str(row["tag"]).strip()
                for row in connection.execute(
                    "SELECT tag FROM reference_tags ORDER BY rowid"
                )
                if str(row["tag"] or "").strip()
            ]
            if not categories or not raw_tags:
                raise ReferenceDataError(
                    "The catalogue reference database contains no usable categories or tags. "
                    f"Restore data/reference.sqlite3 from the application installation.\n"
                    f"Database: {self.path}"
                )

            # Keep exclusions consistent for every consumer of approved tags.
            allowed_tags = {}
            for tag in raw_tags:
                key = tag.casefold()
                if key in {"weblinks", "web links", "documents"}:
                    continue
                if re.search(r"\.[a-z0-9]{1,5}$", key):
                    continue
                allowed_tags.setdefault(key, tag)

            if not allowed_tags:
                raise ReferenceDataError(
                    "The catalogue reference database contains no usable approved tags. "
                    f"Database: {self.path}"
                )

            self.categories = tuple(categories)
            self.tags = tuple(allowed_tags.values())
            self.metadata = metadata

        except ReferenceDataError:
            raise
        except (OSError, sqlite3.Error, ValueError, TypeError) as exc:
            raise ReferenceDataError(
                "The catalogue reference database could not be read or validated.\n"
                f"Database: {self.path}\nDetails: {exc}\n\n"
                "Restore data/reference.sqlite3 from the application installation or backup. "
                "Your catalogue metadata has not been changed by this reader."
            ) from exc
        finally:
            if connection is not None:
                connection.close()
