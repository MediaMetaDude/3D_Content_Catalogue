"""Product-first tag editor for the DAZ Content Catalogue.

The Designer layout lives in ui/TagsTab.ui; this module owns its behaviour.
CMS keywords remain source metadata. Product-specific decisions and manually
selected tags are saved in metadata.sqlite3, with the legacy products.tags
field kept in sync for compatibility with the existing Edit Product form.
"""
from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QRunnable, QThreadPool, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QMessageBox,
    QPushButton,
    QTableWidgetItem,
)

from metadata import MetadataStore


_INVALID_TAGS = {"default", "artist", "weblinks", "web links", "documents"}
_EXTENSION_TAG = re.compile(r"\.[a-z0-9]{1,5}$", re.IGNORECASE)


class TagMetadataScanSignals(QObject):
    finished = Signal(object, str)


class TagMetadataScanReceiver(QObject):
    """Deliver worker completion to the UI thread before touching widgets."""
    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.controller = controller

    @Slot(object, str)
    def handle_finished(self, result, error):
        self.controller._on_scan_finished(result, error)


class TagMetadataScanWorker(QRunnable):
    """Scan and store DAZ CMS keywords away from the UI thread on explicit request."""
    def __init__(self, connection_values, schema, metadata_path):
        super().__init__()
        self.connection_values = dict(connection_values)
        self.schema = schema
        self.metadata_path = str(metadata_path)
        self.signals = TagMetadataScanSignals()

    def run(self):
        conn = None
        store = None
        try:
            import psycopg2
            conn = psycopg2.connect(**self.connection_values)
            conn.set_session(readonly=True, autocommit=False)
            with conn.cursor() as cur:
                cur.execute("SHOW default_transaction_read_only")
                if str(cur.fetchone()[0]).casefold() not in ("on", "true", "1"):
                    raise RuntimeError("PostgreSQL did not confirm read-only mode for tag scanning.")
            from metadata import read_product_metadata
            records = read_product_metadata(conn, self.schema, include_keywords=True)
            store = MetadataStore(self.metadata_path)
            payload = {
                MetadataStore.daz_product_key(token): {**values, "cms_token": token}
                for token, values in records.items()
            }
            store.replace_many_cms_metadata(payload, include_keywords=True)
            vocabulary = store.get_tag_vocabulary()
            tagged_products = int(store.connection.execute(
                "SELECT COUNT(DISTINCT product_key) FROM cms_keywords"
            ).fetchone()[0])
            self.signals.finished.emit({
                "product_count": len(records),
                "tagged_products": tagged_products,
                "vocabulary": vocabulary,
            }, "")
        except Exception as exc:
            self.signals.finished.emit(None, str(exc))
        finally:
            if store is not None:
                try:
                    store.close()
                except Exception:
                    pass
            if conn is not None:
                try:
                    conn.rollback()
                except Exception:
                    pass
                try:
                    conn.close()
                except Exception:
                    pass


class TagsTabController:
    """Controller for the separately-designed Tags tab."""

    def __init__(self, main_window, load_ui):
        self.main = main_window
        self.widget = load_ui("TagsTab.ui")
        self.ui = self.widget
        # QUiLoader returns a QWidget tree rather than a generated Python form;
        # expose named child objects for convenient, stable access below.
        for child in self.ui.findChildren(QObject):
            name = child.objectName()
            if name:
                setattr(self.ui, name, child)
        self.current_product = None
        self.current_product_key = ""
        self.selected_tags: set[str] = set()
        self._vocabulary: list[str] = []
        self._product_rows: list[dict] = []
        self._tag_buttons: dict[str, QPushButton] = {}
        self._busy = False

        self.pages = self.ui.tagsPages
        self.product_table = self.ui.tagsProductTable
        self.thumbnail_grid = self.ui.tagsThumbnailGrid
        self.view_mode = self.ui.tagsViewModeCombo
        self.product_search = self.ui.productSearchEdit
        self.product_status = self.ui.productListStatus
        self.product_name = self.ui.tagEditorProductName
        self.product_details = self.ui.tagEditorProductDetails
        self.tag_search = self.ui.tagSearchEdit
        self.tag_grid = self.ui.tagButtonsGrid
        self.tag_status = self.ui.tagEditorStatus

        self.product_table.setColumnCount(4)
        self.product_table.setHorizontalHeaderLabels(["Product", "Creator", "Store", "Tags"])
        self.product_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.product_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.product_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.product_table.verticalHeader().setVisible(False)
        header = self.product_table.horizontalHeader()
        # Match the main catalogue: all columns can be resized by dragging their
        # header separators, with useful initial widths and no forced stretch.
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(70)
        for column, width in {0: 340, 1: 145, 2: 130, 3: 320}.items():
            self.product_table.setColumnWidth(column, width)

        self.product_search.textChanged.connect(self._filter_products)
        # A double-click opens the tag editor.
        self.product_table.cellDoubleClicked.connect(self._open_clicked_product)
        self.ui.copyTagProductRowButton.clicked.connect(self.copy_selected_row)
        self.ui.tagEditorBackButton.clicked.connect(self.show_product_list)
        self.tag_search.textChanged.connect(self._render_tag_buttons)
        self.ui.scanAllProductsButton.clicked.connect(self.scan_all_products)
        self.ui.saveTagsButton.clicked.connect(self.save_tags)
        self.refresh_products()

    def _metadata_path(self) -> Path:
        settings = self.main.settings
        if settings.get("backend", "SQLite") == "SQLite":
            root = Path(settings.get("sqlite_path") or (Path.home() / "3D_Content_Catalogue" / "catalogue.sqlite3")).expanduser().parent
        else:
            root = Path.home() / "3D_Content_Catalogue"
        return root / "metadata.sqlite3"

    def _products(self) -> list[dict]:
        rows = self.main.all_products()
        return [dict(row) for row in rows]

    @staticmethod
    def _text(row, key) -> str:
        try:
            return str(row[key] or "").strip()
        except (KeyError, TypeError, IndexError):
            return ""

    @staticmethod
    def _split_tags(value) -> list[str]:
        values = {}
        source = value if isinstance(value, (list, tuple, set)) else re.split(r"[,;]", str(value or ""))
        for tag in source:
            tag = " ".join(str(tag or "").split()).strip()
            if not tag:
                continue
            key = tag.casefold()
            if key in _INVALID_TAGS or _EXTENSION_TAG.search(key):
                continue
            values.setdefault(key, tag)
        return list(values.values())

    def _product_key(self, store, product) -> str:
        token = self._text(product, "store_product_id")
        # Keep manual tags on the stable DAZ token key even before CMS metadata has
        # been imported. A later CMS scan can then enrich the same record.
        return store.daz_product_key(token) if token else f"catalogue:{int(product['id'])}"

    def refresh_products(self, *_args):
        """Reload catalogue rows while retaining the current editor if possible."""
        current_id = self._text(self.current_product or {}, "id")
        try:
            self._product_rows = self._products()
            self.product_status.setText(f"{len(self._product_rows):,} products in the local catalogue.")
            self._populate_product_table()
            if current_id:
                self._select_product_row(current_id)
        except Exception as exc:
            self.product_status.setText(f"Could not load products: {exc}")

    def _populate_product_table(self):
        query = self.product_search.text().strip().casefold()
        visible = []
        store = MetadataStore(self._metadata_path())
        try:
            # Bulk-load only tag rows for products in this catalogue. Calling the
            # full metadata reader once per product also reads all content paths and
            # keyword contexts, which is unnecessary and can be very slow.
            product_keys = {}
            for product in self._product_rows:
                token = self._text(product, "store_product_id")
                daz_key = f"daz:{token}" if token else ""
                product_keys[int(product["id"])] = (
                    daz_key if daz_key else f"catalogue:{int(product['id'])}"
                )
            keys = list(dict.fromkeys(product_keys.values()))
            cms_by_key = {}
            manual_by_key = {}
            rejected_by_key = {}
            for start in range(0, len(keys), 800):
                chunk = keys[start:start + 800]
                if not chunk:
                    continue
                marks = ",".join("?" for _ in chunk)
                for row in store.connection.execute(
                    f"SELECT product_key, keyword FROM cms_keywords WHERE product_key IN ({marks})",
                    chunk,
                ).fetchall():
                    cms_by_key.setdefault(str(row[0]), []).append(str(row[1]))
                for row in store.connection.execute(
                    f"SELECT product_key, tag FROM user_tags WHERE product_key IN ({marks})",
                    chunk,
                ).fetchall():
                    manual_by_key.setdefault(str(row[0]), []).append(str(row[1]))
                for row in store.connection.execute(
                    f"SELECT product_key, tag FROM tag_review_decisions "
                    f"WHERE decision='rejected' AND product_key IN ({marks})",
                    chunk,
                ).fetchall():
                    rejected_by_key.setdefault(str(row[0]), set()).add(str(row[1]).casefold())

            for product in self._product_rows:
                display_store = self.main.display_product_store(product)
                searchable = " ".join((
                    self._text(product, "name"),
                    self._text(product, "creator"),
                    display_store,
                    self._text(product, "store_product_id"),
                    self._text(product, "category"),
                )).casefold()
                if query and query not in searchable:
                    continue
                key = product_keys[int(product["id"])]
                rejected = rejected_by_key.get(key, set())
                # The legacy products.tags field may still contain a tag that
                # was saved before its rejection marker existed (or before the
                # current metadata refresh). A recorded user rejection always wins.
                tags = [
                    tag for tag in self._split_tags(self._text(product, "tags"))
                    if tag.casefold() not in rejected
                ]
                seen = {tag.casefold() for tag in tags}
                for tag in self._split_tags(cms_by_key.get(key, [])):
                    if tag.casefold() not in rejected and tag.casefold() not in seen:
                        tags.append(tag)
                        seen.add(tag.casefold())
                for tag in self._split_tags(manual_by_key.get(key, [])):
                    if tag.casefold() not in seen:
                        tags.append(tag)
                        seen.add(tag.casefold())
                visible.append((product, ", ".join(tags)))
        finally:
            store.close()

        self._visible_products = [item[0] for item in visible]
        # Keep the shared batched thumbnail loader in sync with the filtered product list.
        if hasattr(self.main, "result_rows"):
            self.main.result_rows["tags"] = self._visible_products
        self.product_table.setSortingEnabled(False)
        self.product_table.setRowCount(len(visible))
        for row_index, (product, tags) in enumerate(visible):
            values = (
                self._text(product, "name"),
                self._text(product, "creator"),
                self.main.display_product_store(product),
                tags,
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, int(product["id"]))
                self.product_table.setItem(row_index, column, item)
        self.product_table.setSortingEnabled(True)
        # When thumbnails are active, refresh the grid after search/filter changes.
        if (
            hasattr(self.main, "view_stacks")
            and "tags" in self.main.view_stacks
            and self.main.view_stacks["tags"][0].currentIndex() == 1
        ):
            self.main.populate_thumbnail_grid("tags")

    def copy_selected_row(self):
        """Copy the selected visible product row as tab-separated text."""
        row = self.product_table.currentRow()
        if row < 0:
            QMessageBox.information(
                self.widget, "Copy Row", "Select a product row first."
            )
            return
        values = []
        for column in range(self.product_table.columnCount()):
            item = self.product_table.item(row, column)
            values.append(item.text() if item is not None else "")
        QGuiApplication.clipboard().setText("\\t".join(values))
        self.product_status.setText(
            f"Copied row for {values[0] or 'selected product'} to the clipboard."
        )

    def _filter_products(self, *_args):
        if not self._busy:
            self._populate_product_table()

    def _select_product_row(self, product_id):
        for row in range(self.product_table.rowCount()):
            item = self.product_table.item(row, 0)
            if item and str(item.data(Qt.ItemDataRole.UserRole)) == str(product_id):
                self.product_table.selectRow(row)
                return

    def _open_clicked_product(self, row, _column=0):
        item = self.product_table.item(row, 0) if row >= 0 else None
        if item is None:
            return
        product_id = item.data(Qt.ItemDataRole.UserRole)
        product = next(
            (item for item in self._product_rows if str(item.get("id")) == str(product_id)),
            None,
        )
        if product is not None:
            self.open_product(product)

    def _open_clicked_thumbnail(self, item):
        if item is None:
            return
        product_id = item.data(Qt.ItemDataRole.UserRole)
        product = next(
            (row for row in self._product_rows if str(row.get("id")) == str(product_id)),
            None,
        )
        if product is not None:
            self.open_product(product)

    def open_product(self, product):
        self.current_product = dict(product)
        self.current_product_key = ""
        self.selected_tags = set()
        store = None
        try:
            store = MetadataStore(self._metadata_path())
            key = self._product_key(store, product)
            self.current_product_key = key
            rejected = {
                str(row[0]).casefold()
                for row in store.connection.execute(
                    "SELECT tag FROM tag_review_decisions WHERE product_key=? AND decision='rejected'",
                    (key,),
                ).fetchall()
            }
            cms_tags = [
                str(row[0]) for row in store.connection.execute(
                    "SELECT keyword FROM cms_keywords WHERE product_key=? ORDER BY keyword COLLATE NOCASE",
                    (key,),
                ).fetchall()
            ]
            manual_tags = [
                str(row[0]) for row in store.connection.execute(
                    "SELECT tag FROM user_tags WHERE product_key=? ORDER BY tag COLLATE NOCASE",
                    (key,),
                ).fetchall()
            ]
            # Do not resurrect rejected CMS suggestions from the legacy
            # products.tags field; it may contain stale copies from older scans.
            cms_folded = {tag.casefold() for tag in cms_tags}
            manual_folded = {tag.casefold() for tag in manual_tags}
            selected = [
                tag for tag in self._split_tags(self._text(product, "tags"))
                if tag.casefold() not in rejected
                and (tag.casefold() not in cms_folded or tag.casefold() in manual_folded)
            ]
            selected.extend(manual_tags)
            self.selected_tags = {tag.casefold() for tag in selected if tag}
            self._vocabulary = store.get_tag_vocabulary()
        except Exception as exc:
            QMessageBox.warning(self.widget, "Tags", f"Could not load this product's tags: {exc}")
            return
        finally:
            if store is not None:
                store.close()

        self.product_name.setText(self._text(product, "name") or "(Unnamed product)")
        details = " · ".join(
            value for value in (
                self._text(product, "creator"),
                self.main.display_product_store(product),
                self._text(product, "store_product_id"),
            ) if value
        )
        self.product_details.setText(details or "No additional product details.")
        self.tag_search.clear()
        self._render_tag_buttons()
        self.tag_status.setText(
            f"{len(self.selected_tags)} tags selected. Changes are not saved until you click Save Tags."
        )
        self.pages.setCurrentWidget(self.ui.tagEditorPage)

    def _render_tag_buttons(self, *_args):
        while self.tag_grid.count():
            item = self.tag_grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._tag_buttons.clear()
        query = self.tag_search.text().strip().casefold()
        tags = [
            tag for tag in self._vocabulary
            if (not query or query in tag.casefold())
            and tag.casefold() not in _INVALID_TAGS
            and not _EXTENSION_TAG.search(tag.casefold())
        ]
        columns = 4
        for index, tag in enumerate(tags):
            button = QPushButton(tag)
            button.setCheckable(True)
            button.setChecked(tag.casefold() in self.selected_tags)
            button.setToolTip("Selected" if button.isChecked() else "Not selected")
            button.toggled.connect(lambda checked, value=tag: self._tag_toggled(value, checked))
            button.setMinimumHeight(30)
            button.setStyleSheet(
                "QPushButton { text-align: left; padding: 5px 8px; }"
                "QPushButton:checked { font-weight: 600; border: 2px solid palette(highlight); }"
            )
            self.tag_grid.addWidget(button, index // columns, index % columns)
            self._tag_buttons[tag.casefold()] = button
        if not tags:
            self.tag_status.setText("No vocabulary tags match this search.")

    def _tag_toggled(self, tag, checked):
        if checked:
            self.selected_tags.add(tag.casefold())
        else:
            self.selected_tags.discard(tag.casefold())
        button = self._tag_buttons.get(tag.casefold())
        if button is not None:
            button.setToolTip("Selected" if checked else "Not selected")
        self.tag_status.setText(
            f"{len(self.selected_tags)} tags selected. Changes are not saved until you click Save Tags."
        )

    def show_product_list(self):
        self.pages.setCurrentWidget(self.ui.productListPage)

    def scan_all_products(self):
        """Explicitly scan CMS keywords in the background, then refresh tag controls."""
        if self._busy:
            return
        if str(self.main.settings.get("catalogue_mode", "cms_only")) == "installer_only":
            self._finish_local_tag_refresh()
            return
        try:
            schema = self.main.cmsSchemaEdit.text().strip() or "dzcontent"
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", schema):
                raise RuntimeError("Schema must contain only letters, numbers and underscores.")
            worker = TagMetadataScanWorker(
                self.main.cms_connection_values(), schema, self._metadata_path()
            )
            self._active_scan_worker = worker
            self._scan_receiver = TagMetadataScanReceiver(self, self.widget)
            self._busy = True
            self.ui.scanAllProductsButton.setEnabled(False)
            self.product_status.setText("Scanning DAZ CMS keywords in the background…")
            self.tag_status.setText("Scanning DAZ CMS keywords in the background…")
            worker.signals.finished.connect(self._scan_receiver.handle_finished)
            QThreadPool.globalInstance().start(worker)
        except Exception as exc:
            self._busy = False
            self.ui.scanAllProductsButton.setEnabled(True)
            QMessageBox.warning(self.widget, "Scan All Products", f"Could not start the tag scan: {exc}")

    def _on_scan_finished(self, result, error):
        self._busy = False
        self._active_scan_worker = None
        self.ui.scanAllProductsButton.setEnabled(True)
        if error:
            QMessageBox.warning(self.widget, "Scan All Products", f"Could not scan DAZ CMS tags: {error}")
            self.product_status.setText("Tag scan failed. Existing tag data has been left in place where possible.")
            self.tag_status.setText(self.product_status.text())
            return
        self._vocabulary = result.get("vocabulary", [])
        self._product_rows = self._products()
        self._populate_product_table()
        if self.pages.currentWidget() is self.ui.tagEditorPage:
            self._render_tag_buttons()

        # The catalogue caches tag metadata separately. Refresh it after a successful
        # scan so newly discovered CMS keywords appear immediately, without restarting.
        self.main._catalogue_tag_cache = None
        self.main.refresh_all()

        catalogue_count = int(self.main.db.rows("SELECT COUNT(*) AS count FROM products")[0]["count"])
        message = (
            f"Scan complete. {catalogue_count:,} catalogue products; "
            f"{result.get('tagged_products', 0):,} products have CMS keywords; "
            f"{len(self._vocabulary):,} vocabulary tags are available."
        )
        self.product_status.setText(message)
        self.tag_status.setText(message)

    def _finish_local_tag_refresh(self):
        try:
            store = MetadataStore(self._metadata_path())
            try:
                vocabulary = store.get_tag_vocabulary()
                tagged_products = int(store.connection.execute(
                    "SELECT COUNT(DISTINCT product_key) FROM ("
                    "SELECT product_key FROM cms_keywords UNION SELECT product_key FROM user_tags)"
                ).fetchone()[0])
            finally:
                store.close()
            self._vocabulary = vocabulary
            self._product_rows = self._products()
            self._populate_product_table()
            if self.pages.currentWidget() is self.ui.tagEditorPage:
                self._render_tag_buttons()
            catalogue_count = int(self.main.db.rows("SELECT COUNT(*) AS count FROM products")[0]["count"])
            message = (
                f"Local tag refresh complete. {catalogue_count:,} catalogue products checked; "
                f"{tagged_products:,} products have saved CMS or manual tags; "
                f"{len(self._vocabulary):,} vocabulary tags are available."
            )
            self.product_status.setText(message)
            self.tag_status.setText(message)
        except Exception as exc:
            QMessageBox.warning(self.widget, "Scan All Products", f"Could not refresh local tag data: {exc}")

    def save_tags(self):
        if not self.current_product or not self.current_product_key:
            QMessageBox.information(self.widget, "Save Tags", "Select a product first, then choose its tags.")
            return
        store = None
        try:
            store = MetadataStore(self._metadata_path())
            key = self.current_product_key
            selected = set(self.selected_tags)
            cms_tags = self._split_tags([
                row[0] for row in store.connection.execute(
                    "SELECT keyword FROM cms_keywords WHERE product_key=?", (key,)
                ).fetchall()
            ])
            existing_manual = self._split_tags([
                row[0] for row in store.connection.execute(
                    "SELECT tag FROM user_tags WHERE product_key=?", (key,)
                ).fetchall()
            ])
            legacy_tags = self._split_tags(self._text(self.current_product, "tags"))
            vocabulary = {tag.casefold(): tag for tag in store.get_tag_vocabulary()}
            selected_labels = []
            for tag in self._vocabulary:
                if tag.casefold() in selected:
                    selected_labels.append(vocabulary.get(tag.casefold(), tag))
            # Preserve a selected existing tag if a legacy/manual entry is no longer
            # present in the vocabulary, while still filtering invalid technical tokens.
            known = {tag.casefold() for tag in selected_labels}
            for tag in self._split_tags(self._text(self.current_product, "tags") + "," + ",".join(existing_manual)):
                if tag.casefold() in selected and tag.casefold() not in known:
                    selected_labels.append(tag)
                    known.add(tag.casefold())

            with store.connection:
                store.connection.execute(
                    "INSERT OR IGNORE INTO product_metadata (product_key, product_name, creator) VALUES (?, ?, ?)",
                    (key, self._text(self.current_product, "name"), self._text(self.current_product, "creator")),
                )
                cms_folded = {tag.casefold() for tag in cms_tags}
                existing_manual_folded = {tag.casefold() for tag in existing_manual}
                # Preserve rejections for deselected DAZ suggestions, including
                # stale copies in products.tags from earlier catalogue scans.
                # Explicitly selecting a tag again clears its rejection marker.
                rejection_candidates = {tag.casefold(): tag for tag in cms_tags}
                for tag in legacy_tags:
                    if tag.casefold() not in existing_manual_folded:
                        rejection_candidates.setdefault(tag.casefold(), tag)
                for tag in rejection_candidates.values():
                    if tag.casefold() in selected:
                        store.connection.execute(
                            "DELETE FROM tag_review_decisions WHERE product_key=? AND tag=? COLLATE NOCASE",
                            (key, tag),
                        )
                    else:
                        store.connection.execute(
                            """INSERT INTO tag_review_decisions (product_key, tag, decision)
                               VALUES (?, ?, 'rejected')
                               ON CONFLICT(product_key, tag) DO UPDATE SET
                                 decision='rejected', updated_at=CURRENT_TIMESTAMP""",
                            (key, tag),
                        )
                for tag in existing_manual:
                    if tag.casefold() not in selected:
                        store.connection.execute(
                            "DELETE FROM user_tags WHERE product_key=? AND tag=? COLLATE NOCASE",
                            (key, tag),
                        )
                for tag in selected_labels:
                    if tag.casefold() not in existing_manual_folded:
                        store.connection.execute(
                            "INSERT OR IGNORE INTO user_tags (product_key, tag) VALUES (?, ?)",
                            (key, tag),
                        )
            # Keep the existing Edit Product form and text search consistent with this editor.
            tags_text = ", ".join(selected_labels)
            self.main.db.execute(
                "UPDATE products SET tags=? WHERE id=?",
                (tags_text, int(self.current_product["id"])),
            )
            connection = getattr(self.main.db, "conn", None)
            if connection is not None and hasattr(connection, "commit"):
                connection.commit()
            self.current_product["tags"] = tags_text
            self.main._catalogue_tag_cache = None
            self.main.refresh_all()
            self.tag_status.setText(f"Saved {len(selected_labels)} tags for {self._text(self.current_product, 'name')}.")
            self.product_status.setText(self.tag_status.text())
            QMessageBox.information(self.widget, "Tags Saved", self.tag_status.text())
        except Exception as exc:
            QMessageBox.warning(self.widget, "Save Tags", f"Could not save tags: {exc}")
        finally:
            if store is not None:
                store.close()
