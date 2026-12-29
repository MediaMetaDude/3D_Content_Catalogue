"""Local metadata database for DAZ CMS metadata and user-maintained tags.

This database is intentionally separate from the main catalogue database. DAZ
DAZ category paths and keywords are filtered through the user's two supplied
allowlists before they are exposed by the application. Technical content types
remain stored as source metadata but do not override the user's category list.

User tags are stored separately so a CMS refresh cannot overwrite them.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Iterable, Mapping, Any


class MetadataStore:
    """Small SQLite repository for product metadata independent of the UI."""

    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(str(self.path))
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self._create_schema()
        self._allowed_categories = self._load_allowed_categories()
        self._allowed_tags = self._load_allowed_tags()
        self._seed_default_tag_vocabulary()

    def _create_schema(self) -> None:
        with self.connection:
            self.connection.executescript("""
                CREATE TABLE IF NOT EXISTS product_metadata (
                    product_key TEXT PRIMARY KEY,
                    cms_token TEXT,
                    product_name TEXT NOT NULL DEFAULT '',
                    creator TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS cms_category_paths (
                    product_key TEXT NOT NULL,
                    category_path TEXT NOT NULL,
                    PRIMARY KEY (product_key, category_path),
                    FOREIGN KEY (product_key) REFERENCES product_metadata(product_key)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS cms_content_types (
                    product_key TEXT NOT NULL,
                    content_type TEXT NOT NULL,
                    PRIMARY KEY (product_key, content_type),
                    FOREIGN KEY (product_key) REFERENCES product_metadata(product_key)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS cms_keywords (
                    product_key TEXT NOT NULL,
                    keyword TEXT NOT NULL,
                    PRIMARY KEY (product_key, keyword),
                    FOREIGN KEY (product_key) REFERENCES product_metadata(product_key)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS cms_content_paths (
                    product_key TEXT NOT NULL,
                    content_path TEXT NOT NULL DEFAULT '',
                    filename TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (product_key, content_path, filename),
                    FOREIGN KEY (product_key) REFERENCES product_metadata(product_key)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS cms_keyword_contexts (
                    product_key TEXT NOT NULL,
                    content_path TEXT NOT NULL DEFAULT '',
                    filename TEXT NOT NULL DEFAULT '',
                    keyword TEXT NOT NULL,
                    is_vendor INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (product_key, content_path, filename, keyword, is_vendor),
                    FOREIGN KEY (product_key) REFERENCES product_metadata(product_key)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS cms_default_load_types (
                    product_key TEXT NOT NULL,
                    content_type TEXT NOT NULL,
                    PRIMARY KEY (product_key, content_type),
                    FOREIGN KEY (product_key) REFERENCES product_metadata(product_key)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS user_tags (
                    product_key TEXT NOT NULL,
                    tag TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (product_key, tag),
                    FOREIGN KEY (product_key) REFERENCES product_metadata(product_key)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS tag_vocabulary (
                    tag TEXT PRIMARY KEY COLLATE NOCASE,
                    source TEXT NOT NULL DEFAULT 'Suggested',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS tag_review_decisions (
                    product_key TEXT NOT NULL,
                    tag TEXT NOT NULL COLLATE NOCASE,
                    decision TEXT NOT NULL CHECK (decision IN ('accepted', 'rejected')),
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (product_key, tag),
                    FOREIGN KEY (product_key) REFERENCES product_metadata(product_key)
                        ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_tag_review_tag_decision
                    ON tag_review_decisions(tag, decision);

                CREATE INDEX IF NOT EXISTS idx_metadata_token
                    ON product_metadata(cms_token);
                CREATE INDEX IF NOT EXISTS idx_cms_keyword
                    ON cms_keywords(keyword);
                CREATE INDEX IF NOT EXISTS idx_cms_category_path
                    ON cms_category_paths(category_path);
                CREATE INDEX IF NOT EXISTS idx_user_tag
                    ON user_tags(tag);
            """)

    @staticmethod
    def _normalise_category_path(value: Any) -> str:
        parts = [part.strip() for part in str(value or "").replace("\\", "/").split("/") if part.strip()]
        while parts and parts[0].casefold() in {"default", "content"}:
            parts.pop(0)
        return "/".join(parts).casefold()

    def _load_allowed_categories(self) -> dict[str, str]:
        path = Path(__file__).resolve().parent / "data" / "root_categories.txt"
        try:
            values = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            values = []
        allowed = {}
        for value in values:
            label = "/".join(part.strip() for part in value.replace("\\", "/").split("/") if part.strip())
            if label:
                allowed.setdefault(self._normalise_category_path(label), label)
        return allowed

    def _load_allowed_tags(self) -> dict[str, str]:
        path = Path(__file__).resolve().parent / "data" / "tag_vocabulary.txt"
        try:
            values = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            values = []
        allowed = {}
        for value in values:
            label = str(value or "").strip()
            if not label or label.startswith("#") or label.casefold() in {"weblinks", "web links", "Documents"}:
                continue
            # Never treat filenames/extensions as tags. DAZ supplies many file
            # extensions, so recognise extension-shaped suffixes generically.
            if re.search(r"\.[A-Za-z0-9]{1,5}$", label):
                continue
            allowed.setdefault(label.casefold(), label)
        return allowed

    def _filter_category_paths(self, values: Iterable[Any]) -> list[str]:
        kept = {}
        for value in self._clean_values(values):
            key = self._normalise_category_path(value)
            if key in self._allowed_categories:
                canonical = self._allowed_categories[key]
                kept.setdefault(canonical.casefold(), canonical)
        return sorted(kept.values(), key=str.casefold)

    def _filter_cms_keywords(
        self, values: Iterable[Any], product_name: Any = "", creator: Any = ""
    ) -> list[str]:
        product_name = str(product_name or "").strip().casefold()
        creator = str(creator or "").strip().casefold()
        kept = {}
        for value in self._clean_values(values):
            key = value.casefold()
            if key not in self._allowed_tags:
                continue
            # "Default" is a CMS placeholder, not a useful catalogue tag.
            # External is deliberately retained; category/path filters provide context.
            if (re.search(r"\.[a-z0-9]{1,5}$", key)
                    or key in {"default", product_name, creator, "artist", "weblinks", "web links", "Documents"}):
                continue
            canonical = self._allowed_tags[key]
            kept.setdefault(key, canonical)
        return sorted(kept.values(), key=str.casefold)

    def _filter_contextual_cms_keywords(
        self,
        values: Iterable[Any],
        product_name: Any = "",
        creator: Any = "",
        category_paths: Iterable[Any] = (),
        content_paths: Iterable[Any] = (),
        keyword_contexts: Iterable[Any] = (),
    ) -> list[str]:
        """Filter approved CMS keywords using product and per-file context.

        Most keywords are vocabulary lookups. A few, notably External, are
        ambiguous when DAZ attaches them to individual files. Avoid promoting
        an anatomy/figure-file keyword into a product-level tag unless the
        product also has clear environment/building context.
        """
        tags = self._filter_cms_keywords(values, product_name, creator)
        if not any(tag.casefold() == "external" for tag in tags):
            return tags

        def text(value: Any) -> str:
            return str(value or "").replace("\\", "/").casefold()

        categories = [text(value) for value in (category_paths or ())]
        paths = []
        for value in content_paths or ():
            if isinstance(value, Mapping):
                paths.append(text(value.get("path")) + "/" + text(value.get("filename")))
            elif isinstance(value, (tuple, list)):
                paths.append("/".join(text(part) for part in value))
            else:
                paths.append(text(value))
        external_context_paths = []
        for value in keyword_contexts or ():
            if not isinstance(value, Mapping):
                continue
            if text(value.get("keyword")).strip(" /") == "external":
                external_context_paths.append(
                    text(value.get("path")) + "/" + text(value.get("filename"))
                )

        identity = text(product_name)
        context_text = " ".join(categories + paths + external_context_paths + [identity])
        anatomy_markers = (
            "/anatomy/", " anatomy", "anatomy ", "genital", "eyelid", "eyelash",
            "genesis", "victoria", "michael", "people/", "figures/",
        )
        environment_markers = (
            "environments", "environment", "buildings", "building", "architecture",
            "exterior", "outdoor", "outdoors", "landscape",
        )
        anatomy_context = any(marker in context_text for marker in anatomy_markers)
        environment_context = any(
            marker in " ".join(categories + paths + [identity])
            for marker in environment_markers
        )
        if anatomy_context and not environment_context:
            return [tag for tag in tags if tag.casefold() != "external"]
        return tags

    def _seed_default_tag_vocabulary(self) -> None:
        """Seed the user's tag allowlist and purge legacy CMS values outside both lists."""
        self.add_vocabulary_tags(self._allowed_tags.values(), source="User supplied list")

        # Opening MetadataStore is a common UI operation (product details,
        # tag edits, search). Once the vocabulary is already canonical, do not
        # scan and rewrite every imported category and keyword on every open.
        vocabulary_rows = self.connection.execute(
            "SELECT tag FROM tag_vocabulary"
        ).fetchall()
        vocabulary_keys = {str(row["tag"] or "").strip().casefold() for row in vocabulary_rows}
        if vocabulary_keys == set(self._allowed_tags):
            return

        with self.connection:
            # Remove legacy vocabulary entries not present in the user's list.
            vocabulary_rows = self.connection.execute(
                "SELECT tag FROM tag_vocabulary"
            ).fetchall()
            for row in vocabulary_rows:
                tag = str(row["tag"] or "").strip()
                key = tag.casefold()
                if (key not in self._allowed_tags
                        or re.search(r"\.[a-z0-9]{1,5}$", key)
                        or key in {"default", "artist", "weblinks", "web links", "Documents"}
                        or self.connection.execute(
                            """SELECT 1 FROM product_metadata
                               WHERE lower(trim(product_name)) = ?
                                  OR lower(trim(creator)) = ? LIMIT 1""",
                            (key, key),
                        ).fetchone()):
                    self.connection.execute("DELETE FROM tag_vocabulary WHERE tag = ?", (tag,))

            # Canonicalise and filter already-imported category paths, not just future imports.
            category_rows = self.connection.execute(
                "SELECT product_key, category_path FROM cms_category_paths"
            ).fetchall()
            kept_categories = []
            for row in category_rows:
                path = self._filter_category_paths([row["category_path"]])
                if path:
                    kept_categories.append((row["product_key"], path[0]))
            self.connection.execute("DELETE FROM cms_category_paths")
            self.connection.executemany(
                "INSERT OR IGNORE INTO cms_category_paths (product_key, category_path) VALUES (?, ?)",
                kept_categories,
            )

            # Canonicalise and filter existing CMS keywords against the user's tag list.
            keyword_rows = self.connection.execute(
                """SELECT k.product_key, k.keyword, p.product_name, p.creator
                   FROM cms_keywords k JOIN product_metadata p ON p.product_key = k.product_key"""
            ).fetchall()
            kept_keywords = []
            for row in keyword_rows:
                values = self._filter_cms_keywords(
                    [row["keyword"]], row["product_name"], row["creator"]
                )
                if values:
                    kept_keywords.append((row["product_key"], values[0]))
            self.connection.execute("DELETE FROM cms_keywords")
            self.connection.executemany(
                "INSERT OR IGNORE INTO cms_keywords (product_key, keyword) VALUES (?, ?)",
                kept_keywords,
            )

    def add_vocabulary_tags(self, tags: Iterable[Any], source: str = "Manual") -> int:
        values = self._clean_values(tags)
        if not values:
            return 0
        with self.connection:
            before = self.connection.total_changes
            self.connection.executemany(
                "INSERT OR IGNORE INTO tag_vocabulary (tag, source) VALUES (?, ?)",
                [(tag, str(source or "Manual")) for tag in values],
            )
            return self.connection.total_changes - before

    def get_tag_vocabulary(self) -> list[str]:
        rows = self.connection.execute(
            "SELECT tag FROM tag_vocabulary ORDER BY tag COLLATE NOCASE"
        ).fetchall()
        return [str(row[0]) for row in rows]

    @staticmethod
    def daz_product_key(token: Any) -> str:
        """Return a stable key for a DAZ CMS product token."""
        value = str(token or "").strip()
        if not value:
            raise ValueError("A DAZ CMS product token is required.")
        return "daz:" + value

    @staticmethod
    def _clean_values(values: Iterable[Any]) -> list[str]:
        cleaned: dict[str, str] = {}
        for value in values or ():
            text = str(value or "").strip()
            if text:
                cleaned.setdefault(text.casefold(), text)
        return sorted(cleaned.values(), key=str.casefold)

    @staticmethod
    def _normalise_content_paths(values: Iterable[Any]) -> list[tuple[str, str]]:
        rows = set()
        for value in values or ():
            if isinstance(value, Mapping):
                path = str(value.get("path") or "").strip()
                filename = str(value.get("filename") or "").strip()
            elif isinstance(value, (tuple, list)) and len(value) >= 2:
                path, filename = str(value[0] or "").strip(), str(value[1] or "").strip()
            else:
                path, filename = str(value or "").strip(), ""
            if path or filename:
                rows.add((path, filename))
        return sorted(rows, key=lambda row: (row[0].casefold(), row[1].casefold()))

    @staticmethod
    def _normalise_keyword_contexts(values: Iterable[Any]) -> list[tuple[str, str, str, int]]:
        rows = set()
        for value in values or ():
            if not isinstance(value, Mapping):
                continue
            path = str(value.get("path") or "").strip()
            filename = str(value.get("filename") or "").strip()
            keyword = str(value.get("keyword") or "").strip()
            if not keyword:
                continue
            raw_vendor = value.get("is_vendor", False)
            is_vendor = int(raw_vendor is True or str(raw_vendor).strip().casefold() in {"1", "t", "true", "yes"})
            rows.add((path, filename, keyword, is_vendor))
        return sorted(rows, key=lambda row: (row[0].casefold(), row[1].casefold(), row[2].casefold(), row[3]))

    def replace_cms_metadata(
        self,
        product_key: str,
        *,
        cms_token: Any = "",
        product_name: Any = "",
        creator: Any = "",
        category_paths: Iterable[Any] = (),
        content_types: Iterable[Any] = (),
        keywords: Iterable[Any] = (),
        default_load_types: Iterable[Any] = (),
        content_paths: Iterable[Any] = (),
        keyword_contexts: Iterable[Any] = (),
    ) -> None:
        """Replace DAZ-sourced fields only; never modify user_tags."""
        key = str(product_key or "").strip()
        if not key:
            raise ValueError("A metadata product key is required.")
        product_name_value = str(product_name or "").strip()
        creator_value = str(creator or "").strip()
        categories = self._filter_category_paths(category_paths)
        types = self._clean_values(content_types)
        path_rows = self._normalise_content_paths(content_paths)
        context_rows = self._normalise_keyword_contexts(keyword_contexts)
        tags = self._filter_contextual_cms_keywords(
            keywords, product_name_value, creator_value, categories, path_rows, context_rows
        )
        default_types = self._clean_values(default_load_types)
        with self.connection:
            self.connection.execute("""
                INSERT INTO product_metadata
                    (product_key, cms_token, product_name, creator, updated_at)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(product_key) DO UPDATE SET
                    cms_token=excluded.cms_token,
                    product_name=excluded.product_name,
                    creator=excluded.creator,
                    updated_at=CURRENT_TIMESTAMP
            """, (key, str(cms_token or "").strip(),
                  str(product_name or "").strip(), str(creator or "").strip()))

            for table, column, values in (
                ("cms_category_paths", "category_path", categories),
                ("cms_content_types", "content_type", types),
                ("cms_default_load_types", "content_type", default_types),
                ("cms_keywords", "keyword", tags),
            ):
                self.connection.execute(
                    f"DELETE FROM {table} WHERE product_key = ?", (key,)
                )
                self.connection.executemany(
                    f"INSERT INTO {table} (product_key, {column}) VALUES (?, ?)",
                    [(key, value) for value in values],
                )

            self.connection.execute("DELETE FROM cms_content_paths WHERE product_key = ?", (key,))
            self.connection.executemany(
                """INSERT OR IGNORE INTO cms_content_paths
                   (product_key, content_path, filename) VALUES (?, ?, ?)""",
                [(key, path, filename) for path, filename in path_rows],
            )
            self.connection.execute("DELETE FROM cms_keyword_contexts WHERE product_key = ?", (key,))
            self.connection.executemany(
                """INSERT OR IGNORE INTO cms_keyword_contexts
                   (product_key, content_path, filename, keyword, is_vendor)
                   VALUES (?, ?, ?, ?, ?)""",
                [(key, path, filename, keyword, is_vendor) for path, filename, keyword, is_vendor in context_rows],
            )

    def replace_many_cms_metadata(
        self, records: Mapping[str, Mapping[str, Any]], *, include_keywords: bool = True
    ) -> None:
        """Replace CMS metadata in one transaction; optionally preserve existing keyword scans."""
        product_rows = []
        category_rows = []
        type_rows = []
        keyword_rows = []
        default_type_rows = []
        content_path_rows = []
        keyword_context_rows = []
        keys = []
        for product_key, metadata in records.items():
            key = str(product_key or "").strip()
            if not key:
                continue
            keys.append(key)
            names = metadata.get("product_names", [])
            creators = metadata.get("creators", [])
            token = str(metadata.get("cms_token") or "").strip()
            product_rows.append((
                key, token,
                str(names[0] if names else metadata.get("product_name", "") or "").strip(),
                str(creators[0] if creators else metadata.get("creator", "") or "").strip(),
            ))
            category_rows.extend(
                (key, value) for value in self._filter_category_paths(metadata.get("category_paths", []))
            )
            type_rows.extend((key, value) for value in self._clean_values(metadata.get("content_types", [])))
            product_name_for_tags = str(
                names[0] if names else metadata.get("product_name", "") or ""
            ).strip()
            creator_for_tags = str(
                creators[0] if creators else metadata.get("creator", "") or ""
            ).strip()
            product_categories = self._filter_category_paths(metadata.get("category_paths", []))
            if include_keywords:
                product_paths = self._normalise_content_paths(metadata.get("content_paths", []))
                product_contexts = self._normalise_keyword_contexts(metadata.get("keyword_contexts", []))
                keyword_rows.extend(
                    (key, value) for value in self._filter_contextual_cms_keywords(
                        metadata.get("keywords", []), product_name_for_tags, creator_for_tags,
                        product_categories, product_paths, product_contexts
                    )
                )
                content_path_rows.extend((key, path, filename) for path, filename in product_paths)
                keyword_context_rows.extend(
                    (key, path, filename, keyword, is_vendor)
                    for path, filename, keyword, is_vendor in product_contexts
                )
            default_type_rows.extend((key, value) for value in self._clean_values(metadata.get("default_load_types", [])))

        if not product_rows:
            return
        # One transaction avoids thousands of slow per-product commits on the UI thread.
        with self.connection:
            self.connection.executemany("""
                INSERT INTO product_metadata
                    (product_key, cms_token, product_name, creator, updated_at)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(product_key) DO UPDATE SET
                    cms_token=excluded.cms_token,
                    product_name=excluded.product_name,
                    creator=excluded.creator,
                    updated_at=CURRENT_TIMESTAMP
            """, product_rows)
            table_rows = [
                ("cms_category_paths", "category_path", category_rows),
                ("cms_content_types", "content_type", type_rows),
                ("cms_default_load_types", "content_type", default_type_rows),
            ]
            if include_keywords:
                table_rows.append(("cms_keywords", "keyword", keyword_rows))
            for table, column, rows in table_rows:
                self.connection.executemany(
                    f"DELETE FROM {table} WHERE product_key = ?", [(key,) for key in keys]
                )
                self.connection.executemany(
                    f"INSERT OR IGNORE INTO {table} (product_key, {column}) VALUES (?, ?)", rows
                )
            if include_keywords:
                self.connection.executemany(
                    "DELETE FROM cms_content_paths WHERE product_key = ?", [(key,) for key in keys]
                )
                self.connection.executemany(
                    """INSERT OR IGNORE INTO cms_content_paths
                       (product_key, content_path, filename) VALUES (?, ?, ?)""",
                    content_path_rows,
                )
                self.connection.executemany(
                    "DELETE FROM cms_keyword_contexts WHERE product_key = ?", [(key,) for key in keys]
                )
                self.connection.executemany(
                    """INSERT OR IGNORE INTO cms_keyword_contexts
                       (product_key, content_path, filename, keyword, is_vendor)
                       VALUES (?, ?, ?, ?, ?)""",
                    keyword_context_rows,
                )

    def add_user_tag(self, product_key: str, tag: str) -> bool:
        """Add a user tag without altering CMS keywords; return whether it was added."""
        key = str(product_key or "").strip()
        value = str(tag or "").strip()
        if not key or not value:
            return False
        self.add_vocabulary_tags([value], source="Manual")
        with self.connection:
            self.connection.execute(
                "INSERT OR IGNORE INTO product_metadata (product_key) VALUES (?)",
                (key,),
            )
            cursor = self.connection.execute(
                "INSERT OR IGNORE INTO user_tags (product_key, tag) VALUES (?, ?)",
                (key, value),
            )
        return cursor.rowcount > 0

    def remove_user_tag(self, product_key: str, tag: str) -> bool:
        with self.connection:
            cursor = self.connection.execute(
                "DELETE FROM user_tags WHERE product_key = ? AND tag = ?",
                (str(product_key or "").strip(), str(tag or "").strip()),
            )
        return cursor.rowcount > 0

    def get_product_metadata(self, product_key: str) -> dict[str, Any]:
        key = str(product_key or "").strip()
        row = self.connection.execute(
            "SELECT * FROM product_metadata WHERE product_key = ?", (key,)
        ).fetchone()
        if row is None:
            return {
                "product_key": key, "cms_token": "", "product_name": "", "creator": "",
                "category_paths": [], "content_paths": [], "keyword_contexts": [],
                "content_types": [], "cms_keywords": [], "user_tags": [],
            }

        def values(table: str, column: str) -> list[str]:
            rows = self.connection.execute(
                f"SELECT {column} FROM {table} WHERE product_key = ? ORDER BY {column} COLLATE NOCASE",
                (key,),
            ).fetchall()
            return [str(item[0]) for item in rows]

        return {
            "product_key": key,
            "cms_token": row["cms_token"] or "",
            "product_name": row["product_name"] or "",
            "creator": row["creator"] or "",
            "category_paths": values("cms_category_paths", "category_path"),
            "content_paths": [
                {"path": str(item["content_path"] or ""), "filename": str(item["filename"] or "")}
                for item in self.connection.execute(
                    """SELECT content_path, filename FROM cms_content_paths
                       WHERE product_key = ? ORDER BY content_path COLLATE NOCASE, filename COLLATE NOCASE""",
                    (key,),
                ).fetchall()
            ],
            "keyword_contexts": [
                {"path": str(item["content_path"] or ""), "filename": str(item["filename"] or ""),
                 "keyword": str(item["keyword"] or ""), "is_vendor": bool(item["is_vendor"])}
                for item in self.connection.execute(
                    """SELECT content_path, filename, keyword, is_vendor FROM cms_keyword_contexts
                       WHERE product_key = ?
                       ORDER BY content_path COLLATE NOCASE, filename COLLATE NOCASE,
                                keyword COLLATE NOCASE, is_vendor""",
                    (key,),
                ).fetchall()
            ],
            "content_types": values("cms_content_types", "content_type"),
            "default_load_types": values("cms_default_load_types", "content_type"),
            "cms_keywords": values("cms_keywords", "keyword"),
            "user_tags": values("user_tags", "tag"),
        }

    def search_keyword(self, keyword: str) -> list[str]:
        """Return metadata product keys with an exact case-insensitive CMS keyword."""
        rows = self.connection.execute(
            "SELECT DISTINCT product_key FROM cms_keywords WHERE keyword = ? COLLATE NOCASE "
            "ORDER BY product_key",
            (str(keyword or "").strip(),),
        ).fetchall()
        return [str(row[0]) for row in rows]

    def close(self) -> None:
        self.connection.close()
