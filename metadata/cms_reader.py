"""Read-only DAZ CMS metadata reader.

Returns the category paths, technical content types and keywords associated with
each DAZ product token. Values are preserved as DAZ supplies them; this module
does not invent or curate a replacement taxonomy.
"""
from __future__ import annotations

import re
from typing import Any


_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _schema_name(schema: str) -> str:
    value = str(schema or "").strip()
    if not _IDENTIFIER.fullmatch(value):
        raise ValueError("CMS schema must contain only letters, numbers and underscores.")
    return value


def _available_tables(conn, schema: str) -> set[str]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema=%s AND table_type='BASE TABLE'",
            (schema,),
        )
        return {str(row[0]) for row in cur.fetchall()}


def read_product_metadata(
    conn, schema: str = "dzcontent", *, include_keywords: bool = True
) -> dict[str, dict[str, Any]]:
    """Read CMS metadata by product token using SELECT-only queries.

    The connection should already be opened in read-only mode by the caller.
    Category paths and content types are always read. Keyword, content-path,
    and per-file keyword-context data are read only when include_keywords=True,
    allowing catalogue import to infer product Type without doing the tag scan.
    """
    schema = _schema_name(schema)
    required = {
        "tblProduct", "tblProductContent", "tblContent", "tblType",
        "tblContentKeyword", "tblKeyword", "tblCategoriesContent", "tblCategories",
    }
    tables = _available_tables(conn, schema)
    missing = required - tables
    if missing:
        raise RuntimeError("Missing legacy CMS tables: " + ", ".join(sorted(missing)))

    with conn.cursor() as cur:
        # The old DAZ CMS category tree is rooted at RecID 10. Keep paths as
        # labels and do not reinterpret them into a second, curated taxonomy.
        cur.execute(f"""
            WITH RECURSIVE category_tree(id, parent_id, full_path, depth) AS (
                SELECT "RecID", "fldCategoryParent", "fldCategoryName"::text, 0
                FROM "{schema}"."tblCategories"
                WHERE "RecID" = 10
                UNION ALL
                SELECT child."RecID", child."fldCategoryParent",
                       parent.full_path || ' / ' || child."fldCategoryName"::text,
                       parent.depth + 1
                FROM "{schema}"."tblCategories" child
                JOIN category_tree parent
                  ON child."fldCategoryParent" = parent.id
                WHERE parent.depth < 100
            )
            SELECT id, full_path FROM category_tree
        """)
        category_paths = {int(row[0]): str(row[1]) for row in cur.fetchall()}

    result: dict[str, dict[str, Any]] = {}

    def record(token: Any) -> dict[str, Any] | None:
        key = str(token or "").strip()
        if not key:
            return None
        return result.setdefault(key, {
            "cms_token": key,
            "product_names": set(),
            "creators": set(),
            "category_paths": set(),
            "content_types": set(),
            "default_load_types": set(),
            "keywords": set(),
            "content_paths": set(),
            "keyword_contexts": set(),
        })

    # Fetch product identifiers/names/creators separately from metadata joins so
    # products with no keywords still get a record when category/type data exists.
    with conn.cursor(name="cms_metadata_products") as cur:
        cur.itersize = 2000
        cur.execute(f"""
            SELECT "fldToken", "fldProductName"::text, "fldArtists"::text
            FROM "{schema}"."tblProduct"
            WHERE "fldToken" IS NOT NULL
        """)
        for token, name, artists in cur:
            item = record(token)
            if item is None:
                continue
            if name and str(name).strip():
                item["product_names"].add(str(name).strip())
            if artists and str(artists).strip():
                item["creators"].add(str(artists).strip())

    with conn.cursor(name="cms_metadata_categories") as cur:
        cur.itersize = 4000
        cur.execute(f"""
            SELECT p."fldToken", cc."fldCategory"
            FROM "{schema}"."tblProduct" p
            JOIN "{schema}"."tblProductContent" pc ON pc."fldProduct" = p."RecID"
            JOIN "{schema}"."tblCategoriesContent" cc ON cc."fldContent" = pc."fldContent"
            WHERE p."fldToken" IS NOT NULL AND cc."fldCategory" IS NOT NULL
        """)
        for token, category_id in cur:
            item = record(token)
            try:
                path = category_paths.get(int(category_id), "")
            except (TypeError, ValueError):
                path = ""
            if item is not None and path:
                item["category_paths"].add(path)

    with conn.cursor(name="cms_metadata_types") as cur:
        cur.itersize = 4000
        cur.execute(f"""
            SELECT p."fldToken", t."fldType"::text, t."fldDefaultLoad"
            FROM "{schema}"."tblProduct" p
            JOIN "{schema}"."tblProductContent" pc ON pc."fldProduct" = p."RecID"
            JOIN "{schema}"."tblContent" c ON c."RecID" = pc."fldContent"
            LEFT JOIN "{schema}"."tblType" t ON t."RecID" = c."fldContentType"
            WHERE p."fldToken" IS NOT NULL AND t."fldType" IS NOT NULL
        """)
        for token, content_type, default_load in cur:
            item = record(token)
            if item is not None and content_type and str(content_type).strip():
                clean_type = str(content_type).strip()
                item["content_types"].add(clean_type)
                if default_load is True or str(default_load).strip().casefold() in {"t", "true", "1", "yes"}:
                    item["default_load_types"].add(clean_type)

    if include_keywords:
        # Keep the original CMS path and filename with each content item so
        # keyword meaning can be evaluated in context rather than as a flat list.
        with conn.cursor(name="cms_metadata_content_paths") as cur:
            cur.itersize = 4000
            cur.execute(f"""
                SELECT p."fldToken", c."fldOriginalPath"::text,
                       c."fldOriginalFilename"::text
                FROM "{schema}"."tblProduct" p
                JOIN "{schema}"."tblProductContent" pc ON pc."fldProduct" = p."RecID"
                JOIN "{schema}"."tblContent" c ON c."RecID" = pc."fldContent"
                WHERE p."fldToken" IS NOT NULL
            """)
            for token, original_path, filename in cur:
                item = record(token)
                if item is None:
                    continue
                path_value = str(original_path or "").strip()
                filename_value = str(filename or "").strip()
                if path_value or filename_value:
                    item["content_paths"].add((path_value, filename_value))
    
        # tblContentKeyword maps a content row to a keyword row:
        # fldContent -> tblContent.RecID; fldAssociation -> tblKeyword.RecID.
        # RecID identifies the association itself; fldIsVendor is a boolean flag.
        with conn.cursor(name="cms_metadata_keywords") as cur:
            cur.itersize = 4000
            cur.execute(f"""
                SELECT p."fldToken", c."fldOriginalPath"::text,
                       c."fldOriginalFilename"::text, k."fldKeyword"::text,
                       ck."fldIsVendor"
                FROM "{schema}"."tblProduct" p
                JOIN "{schema}"."tblProductContent" pc ON pc."fldProduct" = p."RecID"
                JOIN "{schema}"."tblContent" c ON c."RecID" = pc."fldContent"
                JOIN "{schema}"."tblContentKeyword" ck ON ck."fldContent" = c."RecID"
                JOIN "{schema}"."tblKeyword" k ON k."RecID" = ck."fldAssociation"
                WHERE p."fldToken" IS NOT NULL AND k."fldKeyword" IS NOT NULL
            """)
            for token, original_path, filename, keyword, is_vendor in cur:
                item = record(token)
                if item is None or not keyword or not str(keyword).strip():
                    continue
                keyword_value = str(keyword).strip()
                path_value = str(original_path or "").strip()
                filename_value = str(filename or "").strip()
                vendor_value = is_vendor is True or str(is_vendor).strip().casefold() in {"t", "true", "1", "yes"}
                item["keywords"].add(keyword_value)
                item["keyword_contexts"].add((path_value, filename_value, keyword_value, vendor_value))
    
        # Return ordinary JSON-friendly lists in deterministic order.
    for item in result.values():
        for field in ("product_names", "creators", "category_paths", "content_types", "default_load_types", "keywords"):
            item[field] = sorted(item[field], key=str.casefold)
        item["content_paths"] = [
            {"path": path, "filename": filename}
            for path, filename in sorted(item["content_paths"], key=lambda pair: (pair[0].casefold(), pair[1].casefold()))
        ]
        item["keyword_contexts"] = [
            {"path": path, "filename": filename, "keyword": keyword, "is_vendor": is_vendor}
            for path, filename, keyword, is_vendor in sorted(
                item["keyword_contexts"],
                key=lambda value: (value[0].casefold(), value[1].casefold(), value[2].casefold(), value[3]),
            )
        ]
    return result
    return result
