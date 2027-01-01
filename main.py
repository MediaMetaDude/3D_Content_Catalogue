import sys
sys.dont_write_bytecode = True

import json
import hashlib
import sqlite3
import re
import traceback
import difflib
import os
import zipfile
import shlex
import subprocess
import time
from datetime import datetime
from functools import lru_cache
import xml.etree.ElementTree as ET
from pathlib import Path


from PySide6.QtCore import QFile, Qt, QSize, QTimer, QEventLoop, QObject, QRunnable, QThreadPool, Signal, Slot, QUrl, QStringListModel
from PySide6.QtGui import QIcon, QPixmap, QImage, QImageReader, QPainter, QPainterPath, QDesktopServices, QIntValidator
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import (
    QApplication, QAbstractItemView, QDialog, QFileDialog, QHeaderView, QCompleter,
    QMessageBox, QProgressDialog, QTableWidgetItem, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QMenu, QInputDialog,
    QPushButton, QLineEdit, QTableWidget, QListWidget, QStackedWidget,
    QComboBox, QListWidgetItem, QProgressBar,
    QSplitter, QScrollArea, QFrame, QSizePolicy, QToolButton,
)


def _xml_values_from_tree(root):
    """Read XML attributes into a case-folded tag map, ignoring namespaces."""
    result = {}
    for node in root.iter():
        tag = node.tag.rsplit("}", 1)[-1].casefold() if isinstance(node.tag, str) else ""
        value = node.attrib.get("VALUE", node.attrib.get("Value", ""))
        if value and tag and tag not in result:
            result[tag] = value.strip()
    return result


def small_thumbnail_source(row):
    """Resolve installer artwork first, then CMS Support artwork for small views only."""
    try:
        keys = row.keys()
        thumbnail_path = str(row["thumbnail_path"] or "").strip() if "thumbnail_path" in keys else ""
        cms_thumbnail_path = str(row["cms_thumbnail_path"] or "").strip() if "cms_thumbnail_path" in keys else ""
    except (AttributeError, KeyError, TypeError):
        return ""

    # Installer/custom artwork remains preferred. CMS Support paths are often relative
    # (for example Runtime/Support/name.png), so resolve them against DAZ CMS base roots.
    for candidate in (thumbnail_path, cms_thumbnail_path):
        resolved = resolve_catalogue_image_path(candidate)
        if resolved:
            return str(resolved)
    return ""


class ThumbnailBatchSignals(QObject):
    finished = Signal(int, int, object)


class ThumbnailBatchWorker(QRunnable):
    """Decode and prepare a small batch of thumbnails away from the UI thread."""
    def __init__(self, generation, start, rows, size=120, radius=12):
        super().__init__()
        self.generation = generation
        self.start = start
        self.rows = rows
        self.size = size
        self.radius = radius
        self.signals = ThumbnailBatchSignals()

    @staticmethod
    @lru_cache(maxsize=512)
    def _load_image_cached(path, modified_ns, file_size, size, radius, cache_path):
        # Persistent cache first: on later application launches, avoid decoding and
        # processing the original product image again.
        try:
            cached = QImage(cache_path)
            if not cached.isNull():
                return cached
        except (OSError, RuntimeError, TypeError, ValueError):
            pass

        source = QImage(path)
        if source.isNull():
            return QImage()
        source = source.scaled(
            size, size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        result = QImage(source.size(), QImage.Format.Format_ARGB32_Premultiplied)
        result.fill(Qt.GlobalColor.transparent)
        painter = QPainter(result)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        clip = QPainterPath()
        clip.addRoundedRect(0, 0, source.width(), source.height(), radius, radius)
        painter.setClipPath(clip)
        painter.drawImage(0, 0, source)
        painter.end()

        # Write a temporary PNG then replace the cache entry, so an interrupted
        # write cannot leave a half-written thumbnail masquerading as valid.
        try:
            target = Path(cache_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(target.stem + f".{os.getpid()}.{modified_ns}.tmp.png")
            if result.save(str(temporary), "PNG"):
                try:
                    temporary.replace(target)
                except OSError:
                    temporary.unlink(missing_ok=True)
        except (OSError, RuntimeError, TypeError, ValueError):
            # The catalogue must still work if its cache directory is unavailable.
            pass
        return result

    @classmethod
    def load_thumbnail(cls, path, size=120, radius=12):
        try:
            image_path = Path(path)
            if not image_path.is_file():
                return QImage()
            stat = image_path.stat()
            cache_path = thumbnail_cache_path_for_source(image_path, size, radius)
            if cache_path is None:
                return QImage()
            return cls._load_image_cached(
                str(image_path), stat.st_mtime_ns, stat.st_size, size, radius, str(cache_path)
            )
        except (OSError, RuntimeError, TypeError, ValueError):
            return QImage()

    def run(self):
        images = []
        for row in self.rows:
            path = small_thumbnail_source(row)
            images.append(self.load_thumbnail(path, self.size, self.radius) if path else QImage())
        self.signals.finished.emit(self.generation, self.start, images)


class ThumbnailGridReceiver(QObject):
    """Apply worker results on the GUI thread, then schedule the next batch."""
    def __init__(self, owner, key, grid, rows, generation, parent=None):
        super().__init__(parent)
        self.owner = owner
        self.key = key
        self.grid = grid
        self.rows = rows
        self.generation = generation

    @Slot(int, int, object)
    def receive(self, generation, start, images):
        if generation != self.generation:
            return
        if self.key not in self.owner.view_stacks:
            return
        if self.owner.view_stacks[self.key][1] is not self.grid:
            return
        if self.owner.result_rows.get(self.key) is not self.rows:
            return

        for offset, image in enumerate(images):
            if image.isNull():
                continue
            index = start + offset
            item = self.grid.item(index)
            if item is not None:
                item.setIcon(QIcon(QPixmap.fromImage(image)))
                item.setText(str(self.rows[index]["name"] or "Unnamed product"))

        next_start = start + len(images)
        if next_start < len(self.rows):
            QTimer.singleShot(0, lambda: self.owner._load_thumbnail_batch(
                self.key, self.rows, self.generation, next_start, self
            ))


class CMSInstallationCacheSignals(QObject):
    finished = Signal(object, str)


class CMSInstallationCacheWorker(QRunnable):
    """Load DAZ CMS product names without blocking the application UI."""
    def __init__(self, connection_values, configured_schema, start_server_callback):
        super().__init__()
        self.connection_values = dict(connection_values)
        self.configured_schema = configured_schema
        self.start_server_callback = start_server_callback
        self.signals = CMSInstallationCacheSignals()

    def run(self):
        conn = None
        try:
            import psycopg2
            try:
                conn = self._connect_readonly(psycopg2)
            except Exception as first_error:
                # Match the normal CMS connection path: safely start the existing
                # cluster if it is genuinely stopped, then wait for PostgreSQL.
                self.start_server_callback()
                deadline = time.monotonic() + 25.0
                last_error = first_error
                while time.monotonic() < deadline:
                    try:
                        conn = self._connect_readonly(psycopg2)
                        break
                    except Exception as exc:
                        last_error = exc
                        time.sleep(0.5)
                if conn is None:
                    raise RuntimeError(
                        "The DAZ CMS server did not accept a database connection within 25 seconds. "
                        f"Last connection error: {last_error}."
                    )

            with conn.cursor() as cur:
                cur.execute(
                    "SELECT table_schema FROM information_schema.columns "
                    "WHERE lower(table_name)=lower(%s) AND lower(column_name)=lower(%s) "
                    "ORDER BY CASE WHEN table_schema=%s THEN 0 "
                    "WHEN table_schema='public' THEN 1 ELSE 2 END, table_schema",
                    ("tblProduct", "fldProductName", self.configured_schema),
                )
                schema_rows = cur.fetchall()
                if not schema_rows:
                    raise RuntimeError("Could not find tblProduct.fldProductName in the DAZ CMS database.")
                product_schema = str(schema_rows[0][0])
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", product_schema):
                    raise RuntimeError("The CMS product table schema name is invalid.")
                cur.execute(
                    f'SELECT "fldProductName" FROM "{product_schema}"."tblProduct" '
                    'WHERE "fldProductName" IS NOT NULL'
                )
                names = {
                    " ".join(str(row[0] or "").split()).casefold()
                    for row in cur.fetchall()
                    if " ".join(str(row[0] or "").split())
                }
            self.signals.finished.emit(names, "")
        except Exception as exc:
            self.signals.finished.emit(None, str(exc))
        finally:
            if conn is not None:
                try:
                    conn.rollback()
                    conn.close()
                except Exception:
                    pass

    def _connect_readonly(self, psycopg2):
        conn = psycopg2.connect(**self.connection_values)
        try:
            conn.set_session(readonly=True, autocommit=False)
            with conn.cursor() as cur:
                cur.execute("SHOW default_transaction_read_only")
                value = cur.fetchone()[0]
                if str(value).lower() not in ("on", "true", "1"):
                    raise RuntimeError("PostgreSQL did not confirm read-only mode.")
            return conn
        except Exception:
            conn.close()
            raise


class SupportMetadataScanSignals(QObject):
    finished = Signal(object, str)


class SupportMetadataScanWorker(QRunnable):
    """Scan Runtime/Support DSX files away from the UI thread."""
    def __init__(self, roots):
        super().__init__()
        self.roots = [str(root) for root in roots]
        self.signals = SupportMetadataScanSignals()

    @staticmethod
    def _xml_values(root):
        return _xml_values_from_tree(root)

    @staticmethod
    def _path_category(install_path):
        cleaned = str(install_path or "").strip().rstrip("\\\\/")
        return Path(cleaned.replace("\\", "/")).name if cleaned else ""

    def run(self):
        found = {}
        seen = set()
        try:
            for root_path in self.roots:
                support = Path(root_path.strip().strip('"')) / "Runtime" / "Support"
                if not support.is_dir():
                    continue
                for path in support.rglob("*.dsx"):
                    key = str(path).casefold()
                    if key in seen:
                        continue
                    seen.add(key)
                    try:
                        values = self._xml_values(ET.parse(path).getroot())
                    except (ET.ParseError, OSError):
                        continue
                    product_name = values.get("productname", "").strip() or path.stem
                    install_path = values.get("userinstallpath", "").strip()
                    entry = {
                        "name": product_name,
                        "store_id": values.get("storeid", "").strip(),
                        "vendor": values.get("vendor", "").strip(),
                        "product_token": values.get("producttoken", "").strip(),
                        "category": self._path_category(install_path),
                        "path": str(path),
                        "support_stem": path.stem,
                    }
                    found.setdefault(product_name.casefold().strip(), []).append(entry)
            self.signals.finished.emit(found, "")
        except Exception as exc:
            self.signals.finished.emit(None, str(exc))


class CMSMetadataReadSignals(QObject):
    finished = Signal(object, str)


class CMSMetadataReadWorker(QRunnable):
    """Read the legacy DAZ CMS metadata on a worker thread using its own read-only connection."""
    def __init__(self, connection_values, schema, include_keywords=False):
        super().__init__()
        self.connection_values = dict(connection_values)
        self.schema = schema
        self.include_keywords = include_keywords
        self.signals = CMSMetadataReadSignals()

    def run(self):
        conn = None
        try:
            import psycopg2
            conn = psycopg2.connect(**self.connection_values)
            conn.set_session(readonly=True, autocommit=False)
            with conn.cursor() as cur:
                cur.execute("SHOW default_transaction_read_only")
                if str(cur.fetchone()[0]).casefold() not in ("on", "true", "1"):
                    raise RuntimeError("PostgreSQL did not confirm read-only mode for metadata scanning.")
            from metadata import read_product_metadata
            metadata = read_product_metadata(conn, self.schema, include_keywords=self.include_keywords)
            self.signals.finished.emit(metadata, "")
        except Exception as exc:
            self.signals.finished.emit(None, str(exc))
        finally:
            if conn is not None:
                try:
                    conn.rollback()
                except Exception:
                    pass
                try:
                    conn.close()
                except Exception:
                    pass


class ThumbnailCacheWorkerSignals(QObject):
    progress = Signal(str, int, int, str)
    finished = Signal(str, int, int, str)


class ThumbnailCacheWorker(QRunnable):
    """Build/update the persistent cache or remove cache files no longer referenced."""
    def __init__(self, mode, rows):
        super().__init__()
        self.mode = mode
        self.rows = rows
        self.signals = ThumbnailCacheWorkerSignals()

    def run(self):
        total = len(self.rows)
        completed = 0
        missing = 0
        try:
            cache_dir = thumbnail_cache_directory()
            if self.mode == "clean":
                expected = set()
                for index, row in enumerate(self.rows, 1):
                    source = small_thumbnail_source(row)
                    cache_path = thumbnail_cache_path_for_source(source)
                    if cache_path is not None:
                        expected.add(str(cache_path.resolve()).casefold())
                    completed = index
                    if index % 100 == 0 or index == total:
                        self.signals.progress.emit(
                            self.mode, completed, total, f"Checking catalogue images: {completed:,} of {total:,}"
                        )
                removed = 0
                if cache_dir.is_dir():
                    for entry in cache_dir.iterdir():
                        if not entry.is_file():
                            continue
                        if entry.suffix.lower() == ".png" and str(entry.resolve()).casefold() not in expected:
                            try:
                                entry.unlink()
                                removed += 1
                            except OSError:
                                missing += 1
                self.signals.finished.emit(self.mode, removed, missing,
                    f"Cache cleanup complete. Removed {removed:,} obsolete image(s)." if not missing
                    else f"Cache cleanup complete. Removed {removed:,} obsolete image(s); {missing:,} could not be removed.")
                return

            ready = 0
            for index, row in enumerate(self.rows, 1):
                source = small_thumbnail_source(row)
                if not source:
                    missing += 1
                else:
                    image = ThumbnailBatchWorker.load_thumbnail(source)
                    if image.isNull():
                        missing += 1
                    else:
                        ready += 1
                completed = index
                if index % 10 == 0 or index == total:
                    self.signals.progress.emit(
                        self.mode, completed, total, f"Building/updating cache: {completed:,} of {total:,}"
                    )
            self.signals.finished.emit(
                self.mode, ready, missing,
                f"Cache update complete. {ready:,} thumbnail(s) ready; {missing:,} product(s) have no usable thumbnail."
            )
        except Exception as exc:
            self.signals.finished.emit(self.mode, completed, missing, f"Cache operation failed: {exc}")


class AspectPixmapLabel(QLabel):
    """Paint a rounded, aspect-preserving source image without resize recursion."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self._source_pixmap = QPixmap()
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def set_source_pixmap(self, pixmap):
        # Callers pass a QPixmap. Avoid isinstance() here: Python's type checks
        # can themselves trigger the reported __instancecheck__ recursion when
        # Qt is already dispatching nested widget events.
        try:
            self._source_pixmap = QPixmap(pixmap) if not pixmap.isNull() else QPixmap()
        except (AttributeError, TypeError):
            self._source_pixmap = QPixmap()
        self.update()

    def paintEvent(self, event):
        # Do not call QLabel.setPixmap() from resizeEvent. Painting directly
        # avoids changing widget geometry while Qt is processing a resize.
        super().paintEvent(event) if self._source_pixmap.isNull() else None
        if self._source_pixmap.isNull():
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        target = self.contentsRect()
        if target.width() < 1 or target.height() < 1:
            painter.end()
            return

        scaled = self._source_pixmap.scaled(
            target.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        x = target.x() + (target.width() - scaled.width()) // 2
        y = target.y() + (target.height() - scaled.height()) // 2
        radius = min(14.0, scaled.width() / 8, scaled.height() / 8)
        clip = QPainterPath()
        clip.addRoundedRect(x, y, scaled.width(), scaled.height(), radius, radius)
        painter.setClipPath(clip)
        painter.drawPixmap(x, y, scaled)
        painter.end()


class SortableTableWidgetItem(QTableWidgetItem):
    """Table item that sorts numeric columns numerically and text case-insensitively."""
    def __lt__(self, other):
        left = self.data(Qt.ItemDataRole.UserRole)
        right = other.data(Qt.ItemDataRole.UserRole)
        if left is not None and right is not None:
            try:
                return float(left) < float(right)
            except (TypeError, ValueError):
                return str(left).casefold() < str(right).casefold()
        return self.text().casefold() < other.text().casefold()


def normalise_store_text(value, leetspeak=False):
    """Normalise store names and support-file stems for tolerant matching."""
    text = str(value or "").casefold().strip()
    # Treat common separators/punctuation as interchangeable.
    text = re.sub(r"[^a-z0-9]+", "", text)
    if leetspeak:
        # Conservative substitutions; only used as a fallback after normal matching.
        text = text.translate(str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t"}))
    return text

def store_name_match_score(configured_name, candidates):
    """Return a confidence score for a configured store against metadata/stem candidates."""
    target = normalise_store_text(configured_name)
    if not target:
        return 0.0
    target_leet = normalise_store_text(configured_name, leetspeak=True)
    best = 0.0
    for candidate in candidates:
        raw = str(candidate or "").strip()
        if not raw:
            continue
        candidate_norm = normalise_store_text(raw)
        candidate_leet = normalise_store_text(raw, leetspeak=True)
        if not candidate_norm:
            continue
        if candidate_norm == target:
            best = max(best, 1.0)
            continue
        # Store name can be the leading portion of a support stem, e.g. DAZ_3D_74271.
        if len(target) >= 4 and candidate_norm.startswith(target):
            best = max(best, 0.97)
            continue
        # Fuzzy matching is restricted to reasonably long names to avoid matching short stores accidentally.
        if min(len(target), len(candidate_norm)) >= 6:
            ratio = difflib.SequenceMatcher(None, target, candidate_norm).ratio()
            best = max(best, ratio * 0.90)
        if min(len(target_leet), len(candidate_leet)) >= 6:
            ratio = difflib.SequenceMatcher(None, target_leet, candidate_leet).ratio()
            best = max(best, ratio * 0.86)
    return best

APP_DIR = Path.home() / "3D_Content_Catalogue"
SETTINGS_FILE = APP_DIR / "settings.json"
DEFAULT_DB = APP_DIR / "catalogue.sqlite3"
UI_DIR = Path(__file__).resolve().parent / "ui"

# Fixed user-facing taxonomy for Browse by Type. This is deliberately curated:
# dropdown choices never come from product names, filenames, or arbitrary CMS keywords.
@lru_cache(maxsize=1)
def configured_cms_content_roots():
    """Read the last successfully queried DAZ CMS base roots from local settings."""
    try:
        settings = json.loads(SETTINGS_FILE.read_text(encoding="utf-8")) if SETTINGS_FILE.is_file() else {}
    except (OSError, ValueError, TypeError):
        settings = {}
    roots = []
    seen = set()
    for value in settings.get("cms_content_roots", []):
        text = str(value or "").strip()
        if not text:
            continue
        key = text.replace("\\", "/").rstrip("/").casefold()
        if key and key not in seen:
            roots.append(Path(text).expanduser())
            seen.add(key)
    return tuple(roots)


def resolve_catalogue_image_path(value):
    """Resolve an image path directly or relative to registered DAZ CMS content roots."""
    text = str(value or "").strip()
    if not text:
        return None

    # Absolute paths and paths relative to the process working directory get first chance.
    direct = Path(text).expanduser()
    try:
        if direct.is_file():
            return direct
    except (OSError, ValueError):
        pass

    # Normalize DAZ's Windows-style paths regardless of the current platform.
    normalized = text.replace("\\", "/").lstrip("/")
    match = re.search(r"(?:^|/)(Runtime/Support/.*)$", normalized, flags=re.IGNORECASE)
    if match:
        relative = Path(*match.group(1).split("/"))
    else:
        # Some CMS records may contain only the artwork filename.
        if "/" in normalized:
            return None
        relative = Path("Runtime") / "Support" / normalized

    for root in configured_cms_content_roots():
        candidate = root / relative
        try:
            if candidate.is_file():
                return candidate
        except (OSError, ValueError):
            continue
    return None


@lru_cache(maxsize=1)
def thumbnail_cache_directory():
    """Return the persistent thumbnail cache under the configured catalogue folder."""
    try:
        settings = json.loads(SETTINGS_FILE.read_text(encoding="utf-8")) if SETTINGS_FILE.is_file() else {}
    except (OSError, ValueError, TypeError):
        settings = {}
    if settings.get("backend", "SQLite") == "SQLite":
        db_path = Path(settings.get("sqlite_path") or DEFAULT_DB).expanduser()
        catalogue_folder = db_path.parent
    else:
        # MariaDB has no local database file; use the application's local data folder.
        catalogue_folder = APP_DIR
    return catalogue_folder / "cache" / "thumbnails"


def thumbnail_cache_path_for_source(path, size=120, radius=12):
    """Return the persistent cache filename for a source image, or None if unavailable."""
    try:
        image_path = Path(str(path or "")).expanduser()
        if not image_path.is_file():
            return None
        stat = image_path.stat()
        fingerprint = hashlib.sha256(
            f"{image_path.resolve()}|{stat.st_mtime_ns}|{stat.st_size}|{size}|{radius}".encode("utf-8", errors="replace")
        ).hexdigest()
        return thumbnail_cache_directory() / f"{fingerprint}.png"
    except (OSError, RuntimeError, TypeError, ValueError):
        return None


def load_ui(filename, parent=None):
    path = UI_DIR / filename
    ui_file = QFile(str(path))
    if not ui_file.open(QFile.OpenModeFlag.ReadOnly):
        raise RuntimeError(f"Could not open UI file: {path}")
    loader = QUiLoader()
    widget = loader.load(ui_file, parent)
    ui_file.close()
    if widget is None:
        raise RuntimeError(f"Could not load UI file: {path}")
    return widget


def find_layout_item(layout, target):
    """Return the layout and index containing a widget, searching nested layouts."""
    if layout is None:
        return None
    for index in range(layout.count()):
        item = layout.itemAt(index)
        if item.widget() is target:
            return layout, index
        child_layout = item.layout()
        if child_layout is not None:
            found = find_layout_item(child_layout, target)
            if found:
                return found
    return None


def _validate_mariadb_port(value):
    """Validate the configured MariaDB port before passing it to the driver."""
    if isinstance(value, bool) or (
        isinstance(value, float) and not value.is_integer()
    ):
        raise ValueError("MariaDB port must be an integer between 1 and 65535.")
    try:
        port = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("MariaDB port must be an integer between 1 and 65535.") from exc
    if not 1 <= port <= 65535:
        raise ValueError("MariaDB port must be an integer between 1 and 65535.")
    return port


class Database:
    def __init__(self, settings):
        self.settings = settings
        APP_DIR.mkdir(parents=True, exist_ok=True)
        self.conn = None
        self.connect()

    def connect(self):
        backend = self.settings.get("backend", "SQLite")
        if backend == "MariaDB":
            try:
                import pymysql
            except ImportError as exc:
                raise RuntimeError("MariaDB needs PyMySQL. Install it with: pip install PyMySQL") from exc
            self.conn = pymysql.connect(
                host=self.settings.get("maria_host", "localhost"),
                port=_validate_mariadb_port(self.settings.get("maria_port", 3306)),
                user=self.settings.get("maria_user", ""),
                password=self.settings.get("maria_password", ""),
                database=self.settings.get("maria_database", "3d_content_catalogue"),
                charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor,
                autocommit=True
            )
            self.placeholder = "%s"
        else:
            db_path = self.settings.get("sqlite_path") or str(DEFAULT_DB)
            Path(db_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(str(Path(db_path).expanduser()))
            self.conn.row_factory = sqlite3.Row
            self.placeholder = "?"
        self.create_schema()

    def execute(self, sql, params=()):
        if self.settings.get("backend", "SQLite") == "MariaDB":
            cur = self.conn.cursor()
            cur.execute(sql.replace("?", "%s"), params)
            return cur
        cur = self.conn.execute(sql, params)
        # Do not auto-commit individual statements while an explicit transaction is active.
        if not getattr(self, "_transaction_active", False):
            self.conn.commit()
        return cur

    def begin_transaction(self):
        """Begin a transaction for multi-step operations such as catalogue restore."""
        if getattr(self, "_transaction_active", False):
            raise RuntimeError("A database transaction is already active.")
        if self.settings.get("backend", "SQLite") == "MariaDB":
            self.conn.begin()
        else:
            self.conn.execute("BEGIN")
        self._transaction_active = True

    def commit_transaction(self):
        if getattr(self, "_transaction_active", False):
            self.conn.commit()
            self._transaction_active = False

    def rollback_transaction(self):
        if getattr(self, "_transaction_active", False):
            try:
                self.conn.rollback()
            finally:
                self._transaction_active = False

    def create_schema(self):
        if self.settings.get("backend", "SQLite") == "MariaDB":
            self.execute("""CREATE TABLE IF NOT EXISTS products (
                id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(500) NOT NULL,
                creator VARCHAR(255), store VARCHAR(255), store_product_id VARCHAR(255),
                store_prefix VARCHAR(64), category VARCHAR(255), tags TEXT,
                thumbnail_path TEXT, description TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
            self.execute("""CREATE TABLE IF NOT EXISTS archives (
                id INT AUTO_INCREMENT PRIMARY KEY, product_id INT NOT NULL,
                path TEXT NOT NULL, FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
            self.execute("""CREATE TABLE IF NOT EXISTS stores (
                id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(255) NOT NULL UNIQUE, prefix VARCHAR(64) NOT NULL DEFAULT ''
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
            self.execute("""CREATE TABLE IF NOT EXISTS user_installation_status (
                product_key CHAR(64) PRIMARY KEY, status TINYINT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
            try:
                self.execute("ALTER TABLE products MODIFY store_prefix VARCHAR(64)")
            except Exception:
                pass
        else:
            self.execute("""CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
                creator TEXT, store TEXT, store_product_id TEXT, store_prefix TEXT,
                category TEXT, tags TEXT, thumbnail_path TEXT, description TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )""")
            self.execute("""CREATE TABLE IF NOT EXISTS archives (
                id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INTEGER NOT NULL,
                path TEXT NOT NULL, FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
            )""")
            self.execute("""CREATE TABLE IF NOT EXISTS stores (
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, prefix TEXT NOT NULL DEFAULT ''
            )""")
            self.execute("""CREATE TABLE IF NOT EXISTS user_installation_status (
                product_key TEXT PRIMARY KEY, status INTEGER NOT NULL,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )""")
            self.execute("PRAGMA foreign_keys=ON")
        # Catalogue-only CMS fields. These migrations affect only the catalogue DB,
        # never the DAZ CMS connection.
        migrations = [
            ("cms_guid", "TEXT"), ("cms_store_id", "TEXT"),
            ("cms_thumbnail_path", "TEXT"), ("thumbnail_status", "TEXT"),
            ("category_subtype", "TEXT"), ("installer_global_id", "TEXT"),
            ("detail_image_path", "TEXT"), ("store_url", "TEXT"), ("store_url_status", "TEXT")
        ]
        # Inspect the schema once, then add only genuinely missing columns.
        # The previous approach attempted every ALTER TABLE on every launch;
        # those repeated failed DDL operations can slow startup, especially on MariaDB.
        if self.settings.get("backend", "SQLite") == "MariaDB":
            existing_columns = {
                row["Field"] for row in self.rows("SHOW COLUMNS FROM products")
            }
        else:
            existing_columns = {
                row["name"] for row in self.rows("PRAGMA table_info(products)")
            }

        for column, kind in migrations:
            if column in existing_columns:
                continue
            self.execute(f"ALTER TABLE products ADD COLUMN {column} {kind}")
            existing_columns.add(column)

    def rows(self, sql, params=()):
        cur = self.execute(sql, params)
        return cur.fetchall()

    def close(self):
        if self.conn:
            self.conn.close()


def normalize_user_tags(value):
    """Parse comma-separated user tags, trim whitespace, deduplicate and format consistently."""
    values = value.split(",") if isinstance(value, str) else (value or [])
    cleaned = {}
    for item in values:
        tag = " ".join(str(item or "").split()).strip()
        if tag:
            cleaned.setdefault(tag.casefold(), tag)
    return ", ".join(sorted(cleaned.values(), key=str.casefold))


class DropLineEdit(QLineEdit):
    """Line edit that accepts a file dragged from Explorer or Dolphin."""
    def __init__(self, parent=None, on_files=None):
        super().__init__(parent)
        self.on_files = on_files
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        paths = [x for x in paths if Path(x).is_file()]
        if self.on_files and paths:
            self.on_files(paths)
        elif paths:
            self.setText(paths[0])
        event.acceptProposedAction()


class DropListWidget(QListWidget):
    """Archive list accepts one or more dropped archive files."""
    def __init__(self, parent=None, on_files=None):
        super().__init__(parent)
        self.on_files = on_files
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls(): event.acceptProposedAction()
        else: event.ignore()

    def dropEvent(self, event):
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile() and Path(url.toLocalFile()).is_file()]
        if self.on_files and paths: self.on_files(paths)
        event.acceptProposedAction()


class ProductDialog(QDialog):
    def __init__(self, db, parent=None, product_id=None):
        super().__init__(parent)
        self.db = db
        self.product_id = product_id
        # ProductDialog.ui is itself a QDialog. Keep it as the actual dialog
        # instead of wrapping one QDialog inside another (which broke exec() and
        # made double-clicks appear to do nothing). The same loaded form can be
        # embedded in the Add Product tab later by add_product_tab().
        self.ui = load_ui("ProductDialog.ui", parent)
        self.ui.setWindowTitle("Edit Product" if product_id else "Add Product")
        self.archives = []
        # Replace the designer controls with drop-enabled equivalents while preserving their layouts.
        old_thumb = self.ui.thumbnailPathEdit
        thumb_found = find_layout_item(self.ui.layout(), old_thumb)
        if thumb_found:
            thumb_layout, thumb_index = thumb_found
            thumb_layout.removeWidget(old_thumb)
            # Hide and detach the Designer placeholder immediately. deleteLater()
            # alone leaves it alive until Qt processes deferred-delete events, so
            # it can briefly paint at its old default position (0, 0, 100, 30).
            old_thumb.hide()
            old_thumb.setParent(None)
            old_thumb.deleteLater()
            self.ui.thumbnailPathEdit = DropLineEdit(self.ui, on_files=self.drop_thumbnail_files)
            self.ui.thumbnailPathEdit.setObjectName("thumbnailPathEdit")
            thumb_layout.insertWidget(thumb_index, self.ui.thumbnailPathEdit)
        old_list = self.ui.archiveList
        list_found = find_layout_item(self.ui.layout(), old_list)
        if list_found:
            parent_layout, list_index = list_found
            parent_layout.removeWidget(old_list)
            # Prevent the detached Designer placeholder from painting while its
            # deferred deletion is pending.
            old_list.hide()
            old_list.setParent(None)
            old_list.deleteLater()
            self.ui.archiveList = DropListWidget(self.ui, on_files=self.add_archive_paths)
            self.ui.archiveList.setObjectName("archiveList")
            parent_layout.insertWidget(list_index, self.ui.archiveList)
        self.ui.browseThumbnailButton.clicked.connect(self.browse_thumbnail)
        self.ui.addArchiveButton.clicked.connect(self.add_archives)
        self.ui.storeProductIdEdit.textChanged.connect(self.auto_fill_store_fields)
        self.ui.manualInstallationChoice.addItem("Automatic", "")
        self.ui.manualInstallationChoice.addItem("Installed", "1")
        self.ui.manualInstallationChoice.addItem("Not installed", "0")
        self.ui.manualInstallationChoice.setToolTip(
            "Used only when Installer Files is the selected catalogue source."
        )
        self.setup_tag_autocomplete()
        self.ui.storePrefixEdit.setMaxLength(64)
        for url_widget in (
            self.ui.editStoreUrlHeading,
            self.ui.editStoreUrlEdit,
            self.ui.editStoreUrlActionsButton,
            self.ui.editStoreUrlStatusLabel,
        ):
            url_widget.setVisible(bool(product_id))
        url_menu = QMenu(self.ui.editStoreUrlActionsButton)
        url_menu.setMinimumWidth(190)
        url_menu.addAction("Check / Make URL", self.build_store_url)
        url_menu.addAction("Test URL", self.open_store_url)
        url_menu.addAction("Save URL", self.save_store_url)
        self.ui.editStoreUrlActionsButton.setMenu(url_menu)
        self.ui.removeArchiveButton.clicked.connect(self.remove_archive)
        self.ui.cancelButton.clicked.connect(self.ui.reject)
        self.ui.saveProductButton.clicked.connect(self.save)
        if product_id:
            self.populate()

    def _metadata_store_path(self):
        owner = getattr(self.ui, "main_controller", None) or getattr(self, "main_window", None)
        settings = getattr(owner, "settings", {}) if owner is not None else {}
        if settings.get("backend", "SQLite") == "SQLite":
            return Path(settings.get("sqlite_path") or DEFAULT_DB).expanduser().parent / "metadata.sqlite3"
        return APP_DIR / "metadata.sqlite3"

    def _merge_existing_product_tags(self, catalogue_tags, product_name, creator, token):
        """Prepopulate Edit Product with active catalogue, CMS and manual tags."""
        from metadata import MetadataStore
        values = []
        seen = set()
        token = str(token or "").strip()
        key = MetadataStore.daz_product_key(token) if token else f"catalogue:{self.product_id}"
        store = None
        rejected = set()
        metadata = {"cms_keywords": [], "user_tags": []}
        try:
            store = MetadataStore(self._metadata_store_path())
            if token and not store.connection.execute(
                "SELECT 1 FROM product_metadata WHERE product_key=?", (key,)
            ).fetchone():
                key = f"catalogue:{self.product_id}"
            metadata = store.get_product_metadata(key)
            rejected = {
                str(row[0]).casefold()
                for row in store.connection.execute(
                    "SELECT tag FROM tag_review_decisions WHERE product_key=? AND decision='rejected'",
                    (key,),
                ).fetchall()
            }
        except (OSError, sqlite3.Error, ValueError):
            # Editing must remain available even if the optional metadata DB is absent.
            pass
        finally:
            if store is not None:
                store.close()

        def add(value):
            tag = " ".join(str(value or "").split()).strip()
            if not tag:
                return
            folded = tag.casefold()
            if (folded in rejected or folded in seen
                    or folded in {"default", "artist", "documents", str(creator or "").strip().casefold()}
                    or folded == str(product_name or "").strip().casefold()
                    or re.search(r"\\.[a-z0-9]{1,5}$", folded)):
                return
            seen.add(folded)
            values.append(tag)

        for value in re.split(r"[,;]", str(catalogue_tags or "")):
            add(value)
        for value in metadata.get("cms_keywords", []):
            add(value)
        for value in metadata.get("user_tags", []):
            add(value)
        return ", ".join(values)

    def setup_tag_autocomplete(self):
        """Suggest only approved tags from the validated reference database."""
        from reference_data import load_reference_data

        suggestions = {
            value.casefold(): value
            for value in load_reference_data().tags
        }
        self._tag_suggestion_values = sorted(suggestions.values(), key=str.casefold)
        self._tag_suggestion_model = QStringListModel(self._tag_suggestion_values, self.ui.tagsEdit)
        self._tag_completer = QCompleter(self._tag_suggestion_model, self.ui.tagsEdit)
        self._tag_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._tag_completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self._tag_completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.ui.tagsEdit.setCompleter(self._tag_completer)
        self._tag_completer.activated.connect(self._apply_tag_completion)

    def _apply_tag_completion(self, completion):
        """Replace only the tag currently being typed, preserving earlier tags."""
        current = self.ui.tagsEdit.text()
        prefix = current.rsplit(",", 1)[0] if "," in current else ""
        prefix = prefix.rstrip()
        self.ui.tagsEdit.setText(f"{prefix}, {completion}" if prefix else str(completion))

    def populate(self):
        rows = self.db.rows("SELECT * FROM products WHERE id=?", (self.product_id,))
        if not rows:
            return
        row = rows[0]
        def get(key):
            try: return row[key] or ""
            except Exception: return ""
        for widget, key in [
            (self.ui.productNameEdit, "name"), (self.ui.creatorEdit, "creator"),
            (self.ui.storeEdit, "store"), (self.ui.storeProductIdEdit, "store_product_id"),
            (self.ui.storePrefixEdit, "store_prefix"), (self.ui.categoryEdit, "category"),
            (self.ui.tagsEdit, "tags"), (self.ui.thumbnailPathEdit, "thumbnail_path")
        ]:
            value = get(key)
            # Product records may have a numeric Stores-table ID in the store
            # field. Resolve it for the edit/product page as well as the tables.
            if key == "store":
                owner = getattr(self.ui, "main_controller", None) or getattr(self, "main_window", None)
                if owner is not None and hasattr(owner, "display_store_name"):
                    value = owner.display_store_name(value)
            elif key == "tags" and self.product_id:
                value = self._merge_existing_product_tags(
                    value, get("name"), get("creator"), get("store_product_id")
                )
            widget.setText(str(value))
        self.ui.descriptionEdit.setPlainText(str(get("description")))
        self.refresh_manual_installation_choice(row)
        self.ui.editStoreUrlEdit.setText(str(get("store_url")))
        self.ui.editStoreUrlStatusLabel.setText(str(get("store_url_status") or ("Saved URL" if get("store_url") else "No URL saved")))
        self.archives = [str(r["path"]) for r in self.db.rows("SELECT path FROM archives WHERE product_id=?", (self.product_id,))]
        self.refresh_archives()

    def refresh_manual_installation_choice(self, product=None):
        """Restore and enable the manual installation selector according to catalogue mode."""
        owner = getattr(self.ui, "main_controller", None) or getattr(self, "main_window", None)
        mode = owner._catalogue_mode() if owner is not None and hasattr(owner, "_catalogue_mode") else "cms_only"
        manual_allowed = mode == "installer_only"
        # A stored manual choice is irrelevant in modes where CMS is authoritative.
        # Show Automatic in the selector without deleting the saved choice, so it can
        # take effect again if the user switches back to a manual-status mode.
        saved = (
            owner.get_manual_installation_status(product)
            if manual_allowed and owner is not None and product is not None
            and hasattr(owner, "get_manual_installation_status")
            else None
        )
        self.ui.manualInstallationChoice.blockSignals(True)
        self.ui.manualInstallationChoice.setCurrentIndex(
            max(0, self.ui.manualInstallationChoice.findData("" if saved is None else str(saved)))
        )
        self.ui.manualInstallationChoice.blockSignals(False)
        self.ui.manualInstallationChoice.setEnabled(manual_allowed)
        self.ui.manualInstallationChoice.setToolTip(
            "Choose Installed or Not Installed. This choice is saved separately and survives imports."
            if manual_allowed else
            "CMS controls installation status in the selected catalogue mode."
        )

    def drop_thumbnail_files(self, paths):
        image_exts = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
        chosen = next((p for p in paths if Path(p).suffix.lower() in image_exts), None)
        if chosen:
            self.ui.thumbnailPathEdit.setText(chosen)

    def add_archive_paths(self, paths):
        allowed = {".zip", ".rar", ".7z", ".exe", ".msi", ".pkg"}
        for path in paths:
            if Path(path).suffix.lower() in allowed and path not in self.archives:
                self.archives.append(path)
        self.refresh_archives()

    def auto_fill_store_fields(self, value):
        if not value or not hasattr(self, "db"):
            return
        # The loaded UI form is separate from the controller class; retain an explicit reference.
        owner = getattr(self.ui, "main_controller", None)
        if owner is None:
            owner = getattr(self, "main_window", None)
        if owner is None:
            owner = getattr(self.parent(), "main_controller", None)
        if owner and hasattr(owner, "store_match_for_identifier"):
            store = owner.store_match_for_identifier(value)
            if store:
                self.ui.storeEdit.setText(store["name"])
                self.ui.storePrefixEdit.setText(store["prefix"])

    def browse_thumbnail(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose thumbnail", "", "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif);;All files (*)")
        if path:
            self.ui.thumbnailPathEdit.setText(path)

    def add_archives(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Choose package archives", "", "Package files (*.zip *.rar *.7z *.exe *.msi *.pkg);;All files (*)")
        self.add_archive_paths(paths)

    def remove_archive(self):
        row = self.ui.archiveList.currentRow()
        if 0 <= row < len(self.archives):
            self.archives.pop(row)
            self.refresh_archives()

    def refresh_archives(self):
        self.ui.archiveList.clear()
        self.ui.archiveList.addItems(self.archives)

    @staticmethod
    def _slugify_store_candidate(value, remove_apostrophes=True):
        value = str(value or "").casefold().strip()
        value = value.replace("&", " ")
        if remove_apostrophes:
            value = value.replace("'", "")
        value = re.sub(r"[^a-z0-9]+", "-", value)
        return value.strip("-")

    def build_store_url(self):
        if not self.product_id:
            return
        store = self.ui.storeEdit.text().casefold().strip()
        name = self.ui.productNameEdit.text().strip()
        creator = self.ui.creatorEdit.text().strip()
        token = self.ui.storeProductIdEdit.text().strip()
        url = ""
        if store in {"daz", "daz 3d", "daz3d"} and token.isdigit():
            sku = int(token)
            start = (sku // 1000) * 1000
            url = f"https://docs.daz3d.com/doku.php/public/read_me/index/{start:05d}_{start + 999:05d}/{sku}/start"
        elif store in {"renderosity", "renderosity.com"} and token.isdigit():
            url = f"https://www.renderosity.com/mod/bcs/?ViewProduct={token}"
        elif store in {"renderhub", "renderhub.com"} and creator and name:
            url = f"https://www.renderhub.com/{self._slugify_store_candidate(creator)}/{self._slugify_store_candidate(name)}"
        elif store in {"renderotica", "renderotica.com"} and token.isdigit() and name:
            slug = self._slugify_store_candidate(name, remove_apostrophes=False)
            url = f"https://www.renderotica.com/store/sku/{token}_{slug}"
        if not url:
            self.ui.editStoreUrlStatusLabel.setText("No safe URL generated — enter a verified URL if known.")
            return
        self.ui.editStoreUrlEdit.setText(url)
        self.ui.editStoreUrlStatusLabel.setText("Suggested URL — Please verify the page before saving.")

    def open_store_url(self):
        url = self.ui.editStoreUrlEdit.text().strip()
        if not url:
            QMessageBox.information(self.ui, "No store URL", "Please check for a URL or enter a product URL first.")
            return
        if not re.match(r"^https?://", url, flags=re.IGNORECASE):
            QMessageBox.warning(self.ui, "Invalid URL", "The URL must start with http:// or https://.")
            return
        QDesktopServices.openUrl(QUrl(url))

    def save_store_url(self):
        if not self.product_id:
            return
        url = self.ui.editStoreUrlEdit.text().strip()
        if url and not re.match(r"^https?://", url, flags=re.IGNORECASE):
            QMessageBox.warning(self.ui, "Invalid URL", "Enter a complete URL starting with http:// or https://.")
            return
        status = "Manually saved — not verified" if url else ""
        self.db.execute(
            "UPDATE products SET store_url=?, store_url_status=? WHERE id=?",
            (url or None, status or None, self.product_id),
        )
        self.ui.editStoreUrlStatusLabel.setText(status or "URL cleared")
        QMessageBox.information(self.ui, "Store URL saved", "The URL was saved to this catalogue product.")

    def save(self):
        name = self.ui.productNameEdit.text().strip()
        if not name:
            QMessageBox.warning(self, "Missing name", "Please enter a product name.")
            return
        values = (
            name, self.ui.creatorEdit.text().strip(), self.ui.storeEdit.text().strip(),
            self.ui.storeProductIdEdit.text().strip(), self.ui.storePrefixEdit.text().strip().upper(),
            self.ui.categoryEdit.text().strip(), normalize_user_tags(self.ui.tagsEdit.text()),
            self.ui.thumbnailPathEdit.text().strip(), self.ui.descriptionEdit.toPlainText().strip()
        )
        if self.product_id:
            # Capture the metadata key before editing the product identity fields.
            old_rows = self.db.rows("SELECT store_product_id FROM products WHERE id=?", (self.product_id,))
            old_token = str(old_rows[0]["store_product_id"] or "").strip() if old_rows else ""
            self.db.execute("""UPDATE products SET name=?,creator=?,store=?,store_product_id=?,
                store_prefix=?,category=?,tags=?,thumbnail_path=?,description=? WHERE id=?""", values + (self.product_id,))
            self.db.execute("DELETE FROM archives WHERE product_id=?", (self.product_id,))
            pid = self.product_id
            self._sync_saved_product_tags(pid, old_token, values[6])
        else:
            if self.check_duplicate(name, values[2], values[3]):
                answer = QMessageBox.question(self, "Possible duplicate", "A product with a matching store/product ID or similar name may already exist. Save anyway?")
                if answer != QMessageBox.StandardButton.Yes:
                    return
            self.db.execute("""INSERT INTO products
                (name,creator,store,store_product_id,store_prefix,category,tags,thumbnail_path,description)
                VALUES (?,?,?,?,?,?,?,?,?)""", values)
            row = self.db.rows("SELECT id FROM products ORDER BY id DESC LIMIT 1")[0]
            pid = row["id"]
        for path in self.archives:
            self.db.execute("INSERT INTO archives(product_id,path) VALUES (?,?)", (pid, path))

        owner = getattr(self.ui, "main_controller", None) or getattr(self, "main_window", None)
        saved_product_rows = self.db.rows("SELECT * FROM products WHERE id=?", (pid,))
        if owner is not None and saved_product_rows and hasattr(owner, "set_manual_installation_status"):
            saved_product = saved_product_rows[0]
            mode = owner._catalogue_mode()
            manual_allowed = mode == "installer_only"
            if manual_allowed:
                selected_status = self.ui.manualInstallationChoice.currentData()
                owner.set_manual_installation_status(
                    saved_product, None if selected_status in (None, "") else int(selected_status)
                )

        if getattr(self, "embedded", False):
            QMessageBox.information(self.ui, "Product saved", "Product saved to the catalogue.")
            if hasattr(self, "main_window"):
                self.main_window.clear_add_form()
                self.main_window.refresh_all()
        else:
            self.ui.accept()

    def _sync_saved_product_tags(self, product_id, old_token, tags_text):
        """Persist Edit Product tag removals against CMS and user-tag sources."""
        from metadata import MetadataStore

        selected = {tag.casefold(): tag for tag in normalize_user_tags(tags_text).split(",") if tag.strip()}
        key = MetadataStore.daz_product_key(old_token) if old_token else f"catalogue:{product_id}"
        store = None
        try:
            store = MetadataStore(self._metadata_store_path())
            if old_token and not store.connection.execute(
                "SELECT 1 FROM product_metadata WHERE product_key=?", (key,)
            ).fetchone():
                key = f"catalogue:{product_id}"
            cms_tags = [
                str(row[0]) for row in store.connection.execute(
                    "SELECT keyword FROM cms_keywords WHERE product_key=?", (key,)
                ).fetchall()
            ]
            manual_tags = [
                str(row[0]) for row in store.connection.execute(
                    "SELECT tag FROM user_tags WHERE product_key=?", (key,)
                ).fetchall()
            ]
            cms_folded = {tag.casefold() for tag in cms_tags}
            with store.connection:
                for tag in cms_tags:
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
                for tag in manual_tags:
                    if tag.casefold() not in selected:
                        store.connection.execute(
                            "DELETE FROM user_tags WHERE product_key=? AND tag=? COLLATE NOCASE",
                            (key, tag),
                        )
                for tag in selected.values():
                    if tag.casefold() not in cms_folded:
                        store.add_user_tag(key, tag)
        finally:
            if store is not None:
                store.close()

    def exec(self):
        return self.ui.exec()

    def check_duplicate(self, name, store, store_id):
        rows = self.db.rows("SELECT name,store,store_product_id FROM products")
        name_low = name.casefold()
        for row in rows:
            existing_name = str(row["name"] or "").casefold()
            existing_store = str(row["store"] or "").casefold()
            existing_id = str(row["store_product_id"] or "").casefold()
            if store_id and store and existing_store == store.casefold() and existing_id == store_id.casefold():
                return True
            if existing_name == name_low:
                return True
            if len(name_low) > 8 and (name_low in existing_name or existing_name in name_low):
                return True
        return False


class ProductDetailsDialog:
    """Controller for the Designer-based, readable product information page."""
    def __init__(self, controller, product_id, parent=None):
        self.controller = controller
        self.product_id = int(product_id)
        self.ui = load_ui("ProductDetailsDialog.ui", parent)
        self.ui.setWindowTitle("Product Details")

        # Keep the rounded-image rendering behaviour while letting Qt Designer
        # control the image label's position, size and surrounding layout.
        old_image = self.ui.productPageImage

        found = find_layout_item(self.ui.productPageScrollContent.layout(), old_image)
        if found:
            layout, _index = found
            self.image_label = AspectPixmapLabel("No thumbnail available", old_image.parentWidget())
            self.image_label.setObjectName("productPageImage")
            self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.image_label.setMinimumSize(420, 420)
            self.image_label.setMaximumHeight(720)
            self.image_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            self.image_label.setWordWrap(True)
            replaced_item = layout.replaceWidget(old_image, self.image_label)
            if replaced_item is None:
                self.image_label.deleteLater()
                self.image_label = old_image
            else:
                # Detach the Designer placeholder immediately. Deferred deletion
                # alone can leave its old thumbnail box visible beside the new label.
                old_image.hide()
                old_image.setParent(None)
                old_image.deleteLater()
        else:
            self.image_label = old_image

        self.name_label = self.ui.productPageName
        self.subtitle_label = self.ui.productPageSubtitle
        self.metadata = self.ui.productPageMetadata
        self.tags = self.ui.productPageTags
        self.description = self.ui.productPageDescription
        self.tag_picker = QComboBox()
        self.tag_picker.setObjectName("manualTagPicker")
        self.tag_picker.setEditable(True)
        self.tag_picker.setToolTip("Choose an existing tag or type a new manual tag.")
        self.add_tag_button = QPushButton("Add Manual Tag")
        self.remove_tag_button = QPushButton("Remove Selected Manual Tag")
        tag_controls = QHBoxLayout()
        tag_controls.addWidget(self.tag_picker, 1)
        tag_controls.addWidget(self.add_tag_button)
        tag_controls.addWidget(self.remove_tag_button)
        found_tags = find_layout_item(self.ui.productPageScrollContent.layout(), self.tags)
        if found_tags:
            tag_layout, tag_index = found_tags
            tag_layout.insertLayout(tag_index + 1, tag_controls)
        self.add_tag_button.clicked.connect(self.add_manual_tag)
        self.remove_tag_button.clicked.connect(self.remove_manual_tag)
        self.archives = self.ui.productPageArchives
        self.ui.storeUrlEdit.setReadOnly(True)
        self.ui.copyProductDetailsButton.clicked.connect(self.copy_all_details)
        self.ui.closeProductPageButton.clicked.connect(self.ui.accept)
        self.refresh_details()

    def refresh_details(self):
        rows = self.controller.db.rows("SELECT * FROM products WHERE id=?", (self.product_id,))
        if not rows:
            self.name_label.setText("Product not found")
            return
        product = rows[0]
        name = str(product["name"] or "Unnamed product")
        store = self.controller.display_product_store(product) or "Unknown store"
        creator = str(product["creator"] or "").strip()
        self.ui.setWindowTitle(name + " — Product Details")
        self.name_label.setText(name)
        self.subtitle_label.setText(store + (f"  ·  {creator}" if creator else ""))
        saved_url = str(product["store_url"] or "").strip()
        self.ui.storeUrlEdit.setText(saved_url)
        status = str(product["store_url_status"] or "").strip()
        self.ui.storeUrlStatusLabel.setText(status or ("Saved URL" if saved_url else "No URL saved"))

        # Large-image panels must never fall back to small CMS thumbnails.
        image_path = str(product["detail_image_path"] or "").strip()
        pixmap = QPixmap(image_path) if image_path and Path(image_path).is_file() else QPixmap()
        if pixmap.isNull():
            if hasattr(self.image_label, "set_source_pixmap"):
                self.image_label.set_source_pixmap(QPixmap())
            else:
                self.image_label.setPixmap(QPixmap())
            self.image_label.setText("No large artwork available")
        else:
            self.image_label.setText("")
            if hasattr(self.image_label, "set_source_pixmap"):
                self.image_label.set_source_pixmap(pixmap)
            else:
                self.image_label.setPixmap(pixmap)

        archive_rows = self.controller.db.rows(
            "SELECT path FROM archives WHERE product_id=? ORDER BY path", (self.product_id,)
        )

        def display_value(value):
            return str(value).strip() if value else "—"

        # Keep each metadata field on its own line for a cleaner, scannable panel.
        metadata_lines = [
            f"Creator: {display_value(creator)}",
            f"Store: {display_value(store)}",
            f"Product ID: {display_value(product['store_product_id'])}",
            f"Store prefix: {display_value(product['store_prefix'])}",
            f"Type: {display_value(product['category'])}",
        ]

        # Archive availability is based on recorded paths. Do not treat an
        # unavailable drive as proof that an archive has been deleted.
        if not archive_rows:
            archive_status = "— No archive recorded"
        else:
            states = []
            for archive_row in archive_rows:
                archive_path = Path(str(archive_row["path"]))
                try:
                    if archive_path.is_file():
                        states.append("available")
                    elif archive_path.anchor and not Path(archive_path.anchor).exists():
                        states.append("location unavailable")
                    else:
                        states.append("not found")
                except (OSError, ValueError):
                    states.append("status unknown")
            if all(state == "available" for state in states):
                archive_status = f"✓ Available ({len(states)})"
            elif "location unavailable" in states:
                archive_status = "⚠ Location unavailable"
            elif "not found" in states:
                archive_status = "✗ One or more files not found"
            else:
                archive_status = "? Status unknown"

        # CMS status and user overrides are kept separate from archive availability.
        installation_status = self.controller.installation_status_for_product(product)
        metadata_lines.extend([
            f"Installation: {installation_status}",
            f"Archive: {archive_status}",
        ])
        self.metadata.setPlainText("\n".join(metadata_lines))
        manual_tags, cms_keywords, vocabulary, rejected_tags = self._load_product_tag_data(product)
        rejected_folded = {tag.casefold() for tag in rejected_tags}
        # A rejection saved in the Tags tab applies across every display source.
        # The catalogue's legacy tags field can retain old copies, so filter it too.
        cms_keywords = [tag for tag in cms_keywords if tag.casefold() not in rejected_folded]
        catalogue_tags = [
            tag for tag in self.controller._split_product_tags(product["tags"])
            if tag.casefold() not in rejected_folded
        ]
        tag_lines = []
        if cms_keywords:
            tag_lines.append("DAZ CMS keywords:")
            tag_lines.extend(f"  • {tag}" for tag in cms_keywords)
        if catalogue_tags:
            if tag_lines:
                tag_lines.append("")
            tag_lines.append("Catalogue tags:")
            tag_lines.extend(f"  • {tag}" for tag in catalogue_tags)
        if manual_tags:
            if tag_lines:
                tag_lines.append("")
            tag_lines.append("Your manual tags:")
            tag_lines.extend(f"  • {tag}" for tag in manual_tags)
        if not tag_lines:
            tag_lines.append("—")
        self.tags.setPlainText("\n".join(tag_lines))
        self.tag_picker.blockSignals(True)
        current_tag = self.tag_picker.currentText()
        self.tag_picker.clear()
        self.tag_picker.addItems(vocabulary)
        self.tag_picker.setCurrentText(current_tag)
        self.tag_picker.blockSignals(False)
        self.remove_tag_button.setEnabled(bool(manual_tags))
        self.description.setPlainText(str(product["description"] or "—"))
        self.archives.setPlainText(
            "\n".join(str(row["path"]) for row in archive_rows)
            if archive_rows else "No package archives recorded."
        )


    def _metadata_store_path(self):
        return (
            Path(self.controller.settings.get("sqlite_path") or DEFAULT_DB).expanduser().parent
            if self.controller.settings.get("backend", "SQLite") == "SQLite"
            else APP_DIR
        ) / "metadata.sqlite3"

    def _load_product_tag_data(self, product):
        from metadata import MetadataStore
        store = MetadataStore(self._metadata_store_path())
        try:
            token = str(product["store_product_id"] or "").strip()
            key = store.daz_product_key(token) if token else f"catalogue:{self.product_id}"
            if token and not store.connection.execute(
                "SELECT 1 FROM product_metadata WHERE product_key=?", (key,)
            ).fetchone():
                key = f"catalogue:{self.product_id}"
            metadata = store.get_product_metadata(key)
            rejected = [
                str(row[0]) for row in store.connection.execute(
                    "SELECT tag FROM tag_review_decisions WHERE product_key=? AND decision='rejected'",
                    (key,),
                ).fetchall()
            ]
            return (
                metadata.get("user_tags", []),
                metadata.get("cms_keywords", []),
                store.get_tag_vocabulary(),
                rejected,
            )
        finally:
            store.close()

    def _selected_product_key(self):
        from metadata import MetadataStore
        store = MetadataStore(self._metadata_store_path())
        try:
            rows = self.controller.db.rows("SELECT store_product_id FROM products WHERE id=?", (self.product_id,))
            token = str(rows[0]["store_product_id"] or "").strip() if rows else ""
            key = store.daz_product_key(token) if token else f"catalogue:{self.product_id}"
            if token and store.connection.execute(
                "SELECT 1 FROM product_metadata WHERE product_key=?", (key,)
            ).fetchone():
                return key
            return f"catalogue:{self.product_id}"
        finally:
            store.close()

    def add_manual_tag(self):
        tag = self.tag_picker.currentText().strip()
        if not tag:
            return
        key = self._selected_product_key()
        from metadata import MetadataStore
        store = MetadataStore(self._metadata_store_path())
        try:
            store.add_user_tag(key, tag)
        finally:
            store.close()
        self.controller._catalogue_tag_cache = None
        self.controller.refresh_all()
        self.refresh_details()

    def remove_manual_tag(self):
        key = self._selected_product_key()
        manual = []
        in_manual = False
        for line in self.tags.toPlainText().splitlines():
            if line == "Your manual tags:":
                in_manual = True
                continue
            if line == "DAZ CMS keywords:":
                in_manual = False
            if in_manual and line.startswith("  • "):
                manual.append(line[4:])
        if not manual:
            return
        tag, ok = QInputDialog.getItem(self.ui, "Remove Manual Tag", "Choose a manual tag to remove:", manual, 0, False)
        if not ok or not tag:
            return
        from metadata import MetadataStore
        store = MetadataStore(self._metadata_store_path())
        try:
            store.remove_user_tag(key, tag)
        finally:
            store.close()
        self.controller._catalogue_tag_cache = None
        self.controller.refresh_all()
        self.refresh_details()

    def copy_all_details(self):
        parts = [
            self.name_label.text(),
            self.subtitle_label.text(),
            self.metadata.toPlainText(),
            "Tags:\n" + self.tags.toPlainText(),
            "Description / Notes:\n" + self.description.toPlainText(),
            "Package Archives:\n" + self.archives.toPlainText(),
        ]
        QApplication.clipboard().setText("\n\n".join(part for part in parts if part))

    def exec(self):
        return self.ui.exec()


class MainWindow:
    # Keep the database ID as the hidden first column for stable row selection,
    # editing, and sorting; it is not useful as a visible catalogue field.
    HEADERS = ["DB ID", "Product", "Creator", "Store", "Product ID", "Type", "Tags", "Archives"]

    def __init__(self, startup_backend_override=None):
        # Track only a CMS process launched by this catalogue instance. Never assume
        # an already-running DAZ CMS belongs to us.
        self._cms_started_by_this_app = False
        self._cms_started_executable = None
        self._cms_started_data_dir = None
        # Lazy cache of names from DAZ CMS tblProduct; the toolbar can invalidate it.
        self._installed_cms_names = None
        self._cms_installation_cache_loading = False
        self._cms_installation_cache_worker = None
        self._product_details_dialogs = []
        # Bulk-loaded tag display cache; never open/scan metadata.sqlite3 per row.
        self._catalogue_tag_cache = None
        self._cms_category_paths_by_token = {}
        self._cms_main_types = []
        APP_DIR.mkdir(parents=True, exist_ok=True)
        first_run = not SETTINGS_FILE.exists()
        self.settings = self.load_settings()
        if first_run:
            self.run_first_run_setup()
        # A startup-only fallback must not overwrite the user's saved backend.
        # It remains in effect for this session unless the user explicitly saves settings.
        if startup_backend_override:
            self.settings["backend"] = startup_backend_override
        self.db = Database(self.settings)
        self.ui = load_ui("MainWindow.ui")
        self.load_designer_tabs()
        self.populate_theme_combo()
        # Let the window manager choose the available screen size; main() opens maximised.
        self.apply_theme()
        self.ui.catalogueSearchButton.clicked.connect(self.search_catalogue)
        self.ui.catalogueSearchEdit.returnPressed.connect(self.search_catalogue)
        self.ui.clearSearchButton.clicked.connect(self.clear_catalogue_search)
        self.ui.refreshButton.clicked.connect(self.refresh_all)
        self.ui.collectionSearchButton.clicked.connect(self.search_product_collection)
        self.ui.collectionSearchEdit.returnPressed.connect(self.search_product_collection)
        self.ui.collectionClearButton.clicked.connect(self.clear_product_collection_search)
        self.ui.collectionRefreshButton.clicked.connect(self.refresh_product_collection)
        self.ui.addProductButton.clicked.connect(self.add_product)
        self.ui.deleteProductButton.clicked.connect(self.delete_product)
        # Use the row-based cellDoubleClicked signal so opening a product does
        # not depend on currentIndex/currentRow being updated in time.
        self.ui.productsTable.cellDoubleClicked.connect(
            lambda row, column: self.show_product_page_from_table(self.ui.productsTable, row))
        self.ui.advancedResultsTable.cellDoubleClicked.connect(
            lambda row, column: self.show_product_page_from_table(self.ui.advancedResultsTable, row))
        self.ui.browseResultsTable.cellDoubleClicked.connect(
            lambda row, column: self.show_product_page_from_table(self.ui.browseResultsTable, row))
        self.ui.advancedSearchButton.clicked.connect(self.advanced_search)
        self.ui.advancedClearButton.clicked.connect(self.clear_advanced)
        # Enter in any Advanced Search field runs the same search as the Search button.
        for field_name in ("advNameEdit", "advCreatorEdit", "advStoreEdit", "advCategoryEdit",
                           "advTagsEdit", "advProductIdEdit", "advArchiveEdit"):
            getattr(self.ui, field_name).returnPressed.connect(self.advanced_search)
        self.ui.browseButton.clicked.connect(self.browse_category)
        self.ui.browseClearButton.clicked.connect(self.clear_browse_filters)
        self.ui.browseSearchEdit.textChanged.connect(self.browse_category)
        self.ui.browseSearchEdit.returnPressed.connect(self.browse_category)
        self.ui.browseSubtypeCombo.currentIndexChanged.connect(self._browse_subtype_changed)
        self.ui.browseThirdLevelCombo.currentIndexChanged.connect(self.browse_category)
        self.ui.saveSettingsButton.clicked.connect(self.save_settings)
        # Backup and setup controls are defined in MainWindow.ui; Python only
        # connects them to the existing import/export operations.
        self.ui.exportSetupButton.clicked.connect(self.export_setup)
        self.ui.importSetupButton.clicked.connect(self.import_setup)
        self.ui.exportCatalogueButton.clicked.connect(self.export_catalogue)
        self.ui.importCatalogueButton.clicked.connect(self.import_catalogue)
        self.ui.testConnectionButton.clicked.connect(self.test_connection)
        self.ui.themeCombo.currentIndexChanged.connect(self.apply_theme)
        self.add_product_tab()
        self.add_cms_import_tab()
        self.add_store_tab()
        self.add_installer_tab()
        self.add_thumbnail_cache_tab()
        self.add_tags_tab()
        self.setup_product_details_panel()
        self.add_view_switches()
        self.setup_product_collection_details_panel()
        self.ui.productsTable.itemSelectionChanged.connect(self.update_product_details_from_table)
        self.ui.collectionProductsTable.itemSelectionChanged.connect(
            self.update_collection_product_details_from_table
        )
        self.ui.backendCombo.currentIndexChanged.connect(self.backend_changed)
        self.ui.mariaPortDecreaseButton.clicked.connect(lambda: self.adjust_maria_port(-1))
        self.ui.mariaPortIncreaseButton.clicked.connect(lambda: self.adjust_maria_port(1))
        from PySide6.QtGui import QIntValidator
        self.ui.mariaPortSpin.setValidator(QIntValidator(1, 65535, self.ui.mariaPortSpin))
        self.ui.mariaPortSpin.setMaxLength(5)
        self.fill_settings()
        self.backend_changed()
        self.refresh_all()
        self.fill_table(self.ui.advancedResultsTable, [])
        self.fill_table(self.ui.browseResultsTable, [])
        self.ui.categoryCombo.currentIndexChanged.connect(self._browse_main_type_changed)
        # Start the CMS lookup after the main window has finished initialising.
        # It runs on the thread pool so a slow/unavailable CMS cannot delay startup.
        QTimer.singleShot(0, self.preload_cms_installation_cache)

    def populate_theme_combo(self):
        """Offer only the supported QDarkStyle light and dark palettes."""
        combo = getattr(self.ui, "themeCombo", None)
        if combo is None:
            return

        # QDarkStyleSheet supplies matched light and dark palettes for Qt/PySide6.
        # Keep the selector deliberately small; other local QSS files remain available
        # in the repository for development but are not offered to users.
        self._theme_paths = {
            "Light": "qdarkstyle-light",
            "Dark": "qdarkstyle-dark",
        }
        combo.blockSignals(True)
        try:
            combo.clear()
            combo.addItems(["Light", "Dark"])
        finally:
            combo.blockSignals(False)

    def load_settings(self):
        defaults = {"backend": "SQLite", "theme": "Light", "sqlite_path": str(DEFAULT_DB),
                    "installer_root": "", "catalogue_mode": "cms_only",
                    "installer_type_mappings": {
                        "Characters": {"type": "Figures", "subtype": ""},
                        "Inside Scenes": {"type": "Environments", "subtype": "Interior"},
                        "Outside Scenes": {"type": "Environments", "subtype": "Exterior"}
                    },
                    "maria_host": "localhost", "maria_port": 3306, "maria_user": "",
                    "maria_password": "", "maria_database": "3d_content_catalogue"}
        if SETTINGS_FILE.exists():
            try: defaults.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
            except Exception: pass
        if str(defaults.get("catalogue_mode", "cms_only")) not in ("cms_only", "installer_only"):
            defaults["catalogue_mode"] = "cms_only"
        return defaults

    def run_first_run_setup(self):
        """Collect basic database and installer-location settings on first launch."""
        from PySide6.QtWidgets import QFormLayout, QDialogButtonBox, QSpinBox

        dialog = QDialog()
        dialog.setWindowTitle("Welcome to 3D Content Catalogue")
        dialog.setMinimumWidth(560)
        layout = QVBoxLayout(dialog)
        heading = QLabel("Initial Catalogue Setup")
        heading.setStyleSheet("font-size: 18px; font-weight: bold;")
        layout.addWidget(heading)
        intro = QLabel(
            "Choose where the catalogue database will live and, if available, where your installer archives are stored. "
            "You can change these settings later. You can also skip the installer folder and configure it later."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        db_group = QFrame(dialog)
        db_form = QFormLayout(db_group)
        backend = QComboBox(dialog)
        backend.addItems(["SQLite", "MariaDB"])
        backend.setCurrentText(self.settings.get("backend", "SQLite"))
        db_form.addRow("Database type", backend)
        sqlite_path = QLineEdit(self.settings.get("sqlite_path", str(DEFAULT_DB)), dialog)
        sqlite_row = QHBoxLayout()
        sqlite_row.addWidget(sqlite_path, 1)
        sqlite_browse = QPushButton("Browse…", dialog)
        sqlite_row.addWidget(sqlite_browse)
        sqlite_browse.clicked.connect(lambda: sqlite_path.setText(
            QFileDialog.getSaveFileName(dialog, "Choose catalogue database", sqlite_path.text(), "SQLite database (*.sqlite3 *.db);;All files (*)")[0]
            or sqlite_path.text()))
        db_form.addRow("SQLite database file", sqlite_row)
        mariadb_host = QLineEdit(self.settings.get("maria_host", "localhost"), dialog)
        mariadb_port = QSpinBox(dialog)
        mariadb_port.setRange(1, 65535)
        mariadb_port.setValue(int(self.settings.get("maria_port", 3306)))
        mariadb_user = QLineEdit(self.settings.get("maria_user", ""), dialog)
        mariadb_password = QLineEdit(self.settings.get("maria_password", ""), dialog)
        mariadb_password.setEchoMode(QLineEdit.EchoMode.Password)
        mariadb_name = QLineEdit(self.settings.get("maria_database", "3d_content_catalogue"), dialog)
        db_form.addRow("MariaDB host", mariadb_host)
        db_form.addRow("MariaDB port", mariadb_port)
        db_form.addRow("MariaDB username", mariadb_user)
        db_form.addRow("MariaDB password", mariadb_password)
        db_form.addRow("MariaDB database", mariadb_name)
        layout.addWidget(db_group)

        installer_group = QFrame(dialog)
        installer_form = QFormLayout(installer_group)
        installer_path = QLineEdit(self.settings.get("installer_root", ""), dialog)
        installer_row = QHBoxLayout()
        installer_row.addWidget(installer_path, 1)
        installer_browse = QPushButton("Browse…", dialog)
        installer_row.addWidget(installer_browse)
        installer_browse.clicked.connect(lambda: installer_path.setText(
            QFileDialog.getExistingDirectory(dialog, "Choose installer folder", installer_path.text() or str(Path.home()))
            or installer_path.text()))
        installer_form.addRow("Installer folder (optional)", installer_row)
        layout.addWidget(installer_group)

        mode_group = QFrame(dialog)
        mode_form = QFormLayout(mode_group)
        catalogue_mode = QComboBox(dialog)
        catalogue_mode.addItem("CMS Only", "cms_only")
        catalogue_mode.addItem("Installer Files Only", "installer_only")
        saved_mode = str(self.settings.get("catalogue_mode", "cms_only"))
        mode_index = catalogue_mode.findData(saved_mode)
        catalogue_mode.setCurrentIndex(mode_index if mode_index >= 0 else 0)
        mode_help = QLabel(
            "Choose which data sources the catalogue should use. The detailed import, update, and removal "
            "behaviour for each mode will be configured separately. You can change this later in Settings."
        )
        mode_help.setWordWrap(True)
        mode_form.addRow("Catalogue data sources", catalogue_mode)
        mode_form.addRow(mode_help)
        layout.addWidget(mode_group)

        disclaimer = QLabel(
            "The first scan of a large collection may take several minutes or longer, especially on slower drives. "
            "During a large import or scan, the application may appear temporarily unresponsive. Please allow it time to finish "
            "and avoid closing it while it is working. Progress/status messages will be shown where possible."
        )
        disclaimer.setWordWrap(True)
        disclaimer.setFrameShape(QFrame.Shape.StyledPanel)
        disclaimer.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(disclaimer)

        def update_backend_fields():
            is_sqlite = backend.currentText() == "SQLite"
            sqlite_path.setEnabled(is_sqlite)
            sqlite_browse.setEnabled(is_sqlite)
            for widget in (mariadb_host, mariadb_port, mariadb_user, mariadb_password, mariadb_name):
                widget.setEnabled(not is_sqlite)
        backend.currentTextChanged.connect(update_backend_fields)
        update_backend_fields()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        # Closing/cancelling setup keeps the safe SQLite defaults and lets the app start.
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.settings.update({
                "backend": backend.currentText(),
                "sqlite_path": sqlite_path.text().strip() or str(DEFAULT_DB),
                "installer_root": installer_path.text().strip(),
                "catalogue_mode": ("installer_only" if catalogue_mode.currentData() == "installer_only" else "cms_only"),
                "maria_host": mariadb_host.text().strip() or "localhost",
                "maria_port": mariadb_port.value(),
                "maria_user": mariadb_user.text().strip(),
                "maria_password": mariadb_password.text(),
                "maria_database": mariadb_name.text().strip() or "3d_content_catalogue",
            })
        try:
            SETTINGS_FILE.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
        except OSError:
            pass

    def fill_settings(self):
        saved_theme = str(self.settings.get("theme", "Light"))
        # Migrate previous theme names to the new two-choice selector.
        if saved_theme in ("Light", "Dark"):
            saved_theme = "Dark"
        elif saved_theme not in ("Light", "Dark"):
            saved_theme = "Light"
        self.ui.themeCombo.setCurrentText(saved_theme)
        if hasattr(self.ui, "catalogueModeCombo"):
            combo = self.ui.catalogueModeCombo
            saved_mode = str(self.settings.get("catalogue_mode", "cms_only"))
            if saved_mode not in ("cms_only", "installer_only"):
                saved_mode = "cms_only"
            mode_index = combo.findData(saved_mode)
            if mode_index < 0:
                # QUiLoader may expose Designer userData as an item index/value.
                saved_label = "Installer Files Only" if saved_mode == "installer_only" else "CMS Only"
                mode_index = combo.findText(saved_label, Qt.MatchFlag.MatchFixedString)
            combo.setCurrentIndex(mode_index if mode_index >= 0 else 0)
        self.ui.backendCombo.setCurrentText(self.settings.get("backend", "SQLite"))
        self.ui.sqlitePathEdit.setText(self.settings.get("sqlite_path", str(DEFAULT_DB)))
        self.ui.mariaHostEdit.setText(self.settings.get("maria_host", "localhost"))
        try:
            port = max(1, min(65535, int(self.settings.get("maria_port", 3306))))
        except (TypeError, ValueError):
            port = 3306
        self.ui.mariaPortSpin.setText(str(port))

    def maria_port_value(self):
        try:
            return max(1, min(65535, int(self.ui.mariaPortSpin.text())))
        except (TypeError, ValueError):
            return 3306

    def adjust_maria_port(self, delta):
        self.ui.mariaPortSpin.setText(
            str(max(1, min(65535, self.maria_port_value() + delta)))
        )

    def collect_settings(self):
        # Some .ui loaders do not reliably expose per-item userData. Fall back to
        # the visible label so "Installer files only" cannot silently save the
        # default mode when currentData() is empty.
        mode = self.settings.get("catalogue_mode", "cms_only")
        if hasattr(self.ui, "catalogueModeCombo"):
            mode_data = self.ui.catalogueModeCombo.currentData()
            if str(mode_data or "") in ("cms_only", "installer_only"):
                mode = str(mode_data)
            else:
                selected_label = self.ui.catalogueModeCombo.currentText().strip().casefold()
                if selected_label == "cms only":
                    mode = "cms_only"
                elif selected_label == "installer files only":
                    mode = "installer_only"

        return {
            "theme": self.ui.themeCombo.currentText(),
            "backend": self.ui.backendCombo.currentText(),
            "sqlite_path": self.ui.sqlitePathEdit.text().strip() or str(DEFAULT_DB),
            "maria_host": self.ui.mariaHostEdit.text().strip() or "localhost",
            "maria_port": self.maria_port_value(),
            "maria_user": self.ui.mariaUserEdit.text().strip(),
            "maria_password": self.ui.mariaPasswordEdit.text(),
            "maria_database": self.ui.mariaDatabaseEdit.text().strip() or "3d_content_catalogue",
            "catalogue_mode": mode,
            "installer_root": self.installerRootEdit.text().strip() if hasattr(self, "installerRootEdit") else self.settings.get("installer_root", ""),
        }

    @staticmethod
    def _write_settings_file(settings):
        """Replace the saved settings atomically, preserving the old file on failure."""
        temporary = SETTINGS_FILE.with_name(SETTINGS_FILE.name + ".tmp")
        try:
            temporary.write_text(json.dumps(settings, indent=2), encoding="utf-8")
            temporary.replace(SETTINGS_FILE)
        except Exception:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            raise

    def apply_theme(self, *_):
        """Apply the selected theme from its standalone stylesheet."""
        if not hasattr(self, "ui"):
            return

        selected_theme = self.ui.themeCombo.currentText() or "Light"
        styles_dir = Path(__file__).resolve().parent / "styles"
        theme_name = "Light.qss" if selected_theme == "Light" else "Dark.qss"
        theme_path = styles_dir / theme_name
        warning = ""
        try:
            stylesheet = theme_path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as exc:
            warning = f"Could not read {theme_name}: {exc}"
            stylesheet = ""

        self.ui.setStyleSheet(stylesheet)
        main_tab_bar = self.ui.mainTabs.tabBar() if hasattr(self.ui, "mainTabs") else None
        if main_tab_bar is not None:
            main_tab_bar.setExpanding(True)
        self.apply_catalogue_header_styles()
        if warning and hasattr(self.ui, "statusLabel"):
            self.ui.statusLabel.setText(warning)

    def apply_catalogue_header_styles(self):
        """Style built-in headers; let custom QSS themes style them themselves."""
        if not hasattr(self, "productDetailsTitle") or self.productDetailsTitle is None:
            return
        selected_theme = self.ui.themeCombo.currentText() if hasattr(self, "ui") and hasattr(self.ui, "themeCombo") else ""
        # Let QDarkStyleSheet provide consistent neutral heading colours in both palettes.
        # Clear the older Mint-specific inline colours so the green accent does not leak through.
        if selected_theme in ("Light", "Dark"):
            self.productDetailsTitle.setStyleSheet("")
            if hasattr(self, "productDetailsHint") and self.productDetailsHint is not None:
                self.productDetailsHint.setStyleSheet("")
            return
        dark = selected_theme == "Dark"
        if dark:
            title_style = (
                "QLabel { color: #a8d7cd; font-size: 16px; font-weight: 600; "
                "background-color: #303c3e; border: 1px solid #3c4a4b; "
                "border-radius: 9px; padding: 8px 10px; }"
            )
            hint_style = (
                "QLabel { color: #bdccca; background-color: #293335; "
                "border: 1px solid #3c4a4b; border-radius: 8px; "
                "padding: 6px 10px; }"
            )
        else:
            title_style = (
                "QLabel { color: #244b45; font-size: 16px; font-weight: 600; "
                "background-color: #e8efec; border: 1px solid #d2ddda; "
                "border-radius: 9px; padding: 8px 10px; }"
            )
            hint_style = (
                "QLabel { color: #526662; background-color: #ffffff; "
                "border: 1px solid #d2ddda; border-radius: 8px; "
                "padding: 6px 10px; }"
            )
        self.productDetailsTitle.setStyleSheet(title_style)
        if hasattr(self, "productDetailsHint") and self.productDetailsHint is not None:
            self.productDetailsHint.setStyleSheet(hint_style)

    def backend_changed(self, *_):
        maria = self.ui.backendCombo.currentText() == "MariaDB"
        # Find the composite wrapper by object name. QUiLoader does not
        # consistently expose nested container widgets as Python attributes.
        # Keep the child controls enabled/disabled explicitly as well.
        maria_port_control = self.ui.findChild(QWidget, "mariaPortControl")
        if maria_port_control is not None:
            maria_port_control.setEnabled(maria)
        for name in (
            "mariaHostEdit", "mariaPortSpin", "mariaPortDecreaseButton",
            "mariaPortIncreaseButton", "mariaUserEdit", "mariaPasswordEdit",
            "mariaDatabaseEdit",
        ):
            getattr(self.ui, name).setEnabled(maria)
        self.ui.sqlitePathEdit.setEnabled(not maria)

    def _json_rows(self, table):
        """Return a JSON-safe snapshot of a catalogue table."""
        return [dict(row) for row in self.db.rows("SELECT * FROM " + table)]

    def export_setup(self):
        """Export reusable application settings and store definitions, not product records."""
        path, _ = QFileDialog.getSaveFileName(
            self.ui, "Export Setup", str(Path.home() / "3D_Catalogue_Setup.json"),
            "JSON files (*.json)"
        )
        if not path:
            return
        try:
            current_settings = self.collect_settings()
            # Export only portable preferences; database targets and credentials stay local.
            settings = {
                "theme": current_settings.get("theme", "Light (recommended)"),
                "installer_root": current_settings.get("installer_root", "")
            }
            stores = self._json_rows("stores")
            payload = {
                "format": "3d-content-catalogue-setup",
                "version": 1,
                "settings": settings,
                "stores": stores,
                "notice": "Settings and stores only; product records and passwords are excluded."
            }
            Path(path).write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
            QMessageBox.information(
                self.ui, "Export Setup",
                f"Setup exported successfully.\n\nStores included: {len(stores)}\n\n"
                "Database passwords and the SQLite database path were not included."
            )
        except Exception as exc:
            QMessageBox.critical(self.ui, "Export Setup Failed", str(exc))

    def import_setup(self):
        """Import settings and store definitions while leaving catalogue products untouched."""
        path, _ = QFileDialog.getOpenFileName(
            self.ui, "Import Setup", str(Path.home()), "JSON files (*.json)"
        )
        if not path:
            return
        try:
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
            if payload.get("format") != "3d-content-catalogue-setup" or payload.get("version") != 1:
                raise ValueError("This is not a supported 3D Content Catalogue setup export.")
            incoming_settings = payload.get("settings", {})
            incoming_stores = payload.get("stores", [])
            if not isinstance(incoming_settings, dict) or not isinstance(incoming_stores, list):
                raise ValueError("The setup file has an invalid structure.")
            choice = QMessageBox.question(
                self.ui, "Import Setup",
                "Import the saved application settings and store definitions?\n\n"
                "Existing product records will not be changed. Store definitions with the same name "
                "will be updated. Local database paths and passwords will be kept from this installation.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if choice != QMessageBox.StandardButton.Yes:
                return
            current = dict(self.settings)
            allowed = {"theme", "installer_root", "cms_host", "cms_port", "cms_database",
                       "cms_schema", "cms_user"}
            for key in allowed:
                if key in incoming_settings:
                    current[key] = incoming_settings[key]
            SETTINGS_FILE.write_text(json.dumps(current, indent=2), encoding="utf-8")
            self.settings = current
            self.fill_settings()
            if hasattr(self, "installerRootEdit"):
                self.installerRootEdit.setText(str(current.get("installer_root", "")))
            imported = 0
            for item in incoming_stores:
                name = str(item.get("name") or "").strip()
                prefix = str(item.get("prefix") or "").strip()
                if not name:
                    continue
                existing = self.db.rows("SELECT id FROM stores WHERE name=? LIMIT 1", (name,))
                if existing:
                    self.db.execute("UPDATE stores SET prefix=? WHERE name=?", (prefix, name))
                else:
                    self.db.execute("INSERT INTO stores (name, prefix) VALUES (?, ?)", (name, prefix))
                imported += 1
            self.refresh_stores()
            self.apply_theme()
            QMessageBox.information(
                self.ui, "Import Setup",
                f"Setup imported successfully.\nStore definitions processed: {imported}\n\n"
                "Product records were left untouched. Review the installer root before scanning."
            )
        except Exception as exc:
            QMessageBox.critical(self.ui, "Import Setup Failed", str(exc))

    def export_catalogue(self):
        """Export all catalogue tables to a portable JSON backup."""
        path, _ = QFileDialog.getSaveFileName(
            self.ui, "Export Catalogue", str(Path.home() / "3D_Catalogue_Backup.json"),
            "JSON files (*.json)"
        )
        if not path:
            return
        try:
            tables = {name: self._json_rows(name) for name in ("products", "archives", "stores")}
            payload = {
                "format": "3d-content-catalogue-backup",
                "version": 1,
                "tables": tables,
                "exported_at": datetime.now().astimezone().isoformat()
            }
            Path(path).write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
            QMessageBox.information(
                self.ui, "Export Catalogue",
                "Catalogue backup exported successfully.\n\n"
                f"Products: {len(tables['products'])}\nArchives: {len(tables['archives'])}\n"
                f"Stores: {len(tables['stores'])}"
            )
        except Exception as exc:
            QMessageBox.critical(self.ui, "Export Catalogue Failed", str(exc))

    def import_catalogue(self):
        """Restore a full catalogue backup with progress feedback and transaction safety."""
        path, _ = QFileDialog.getOpenFileName(
            self.ui, "Import Catalogue", str(Path.home()), "JSON files (*.json)"
        )
        if not path:
            return

        progress = None
        transaction_started = False
        try:
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
            if payload.get("format") != "3d-content-catalogue-backup" or payload.get("version") != 1:
                raise ValueError("This is not a supported catalogue backup.")
            tables = payload.get("tables", {})
            if not all(isinstance(tables.get(name), list) for name in ("products", "archives", "stores")):
                raise ValueError("The backup is missing one or more required tables.")
            products, archives, stores = tables["products"], tables["archives"], tables["stores"]
            choice = QMessageBox.question(
                self.ui, "Replace Catalogue",
                "This will REPLACE all products, archive links and store definitions in the currently "
                "connected catalogue database. This cannot be undone. Export a backup first if you need "
                "to preserve the current contents.\n\n"
                "Large backups may take a little while to restore. The application will show progress "
                "while it works. Please do not close the application during the restore.\n\nContinue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if choice != QMessageBox.StandardButton.Yes:
                return

            def table_columns(table):
                if self.settings.get("backend", "SQLite") == "MariaDB":
                    return {str(row["Field"]) for row in self.db.rows("SHOW COLUMNS FROM " + table)}
                return {str(row["name"]) for row in self.db.rows("PRAGMA table_info(" + table + ")")}

            product_cols = table_columns("products")
            archive_cols = table_columns("archives")
            store_cols = table_columns("stores")
            total = len(stores) + len(products) + len(archives) + 3
            progress = QProgressDialog(
                "Preparing to restore catalogue…", "Cancel", 0, max(total, 1), self.ui
            )
            progress.setWindowTitle("Restoring Catalogue Backup")
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.setMinimumDuration(0)
            progress.setAutoClose(False)
            progress.setAutoReset(False)
            progress.setValue(0)
            progress.setLabelText(
                f"Restoring backup with {len(products):,} products, "
                f"{len(archives):,} archive links and {len(stores):,} stores.\n"
                "Large backups can take a little while. Please wait…"
            )
            QApplication.processEvents()

            def update_progress(label, completed):
                progress.setLabelText(label)
                progress.setValue(min(completed, total))
                QApplication.processEvents()
                if progress.wasCanceled():
                    raise InterruptedError("Catalogue restore was cancelled.")

            self.db.begin_transaction()
            transaction_started = True
            self.db.execute("DELETE FROM archives")
            self.db.execute("DELETE FROM products")
            self.db.execute("DELETE FROM stores")
            update_progress("Cleared existing catalogue records…", 1)

            for index, item in enumerate(stores, 1):
                row = {key: value for key, value in item.items() if key in store_cols}
                if row.get("name"):
                    cols = list(row)
                    marks = ", ".join("?" for _ in cols)
                    self.db.execute(
                        "INSERT INTO stores (" + ", ".join(cols) + ") VALUES (" + marks + ")",
                        tuple(row[col] for col in cols)
                    )
                if index % 25 == 0 or index == len(stores):
                    update_progress(f"Restoring stores: {index:,} of {len(stores):,}…", 1 + index)

            for index, item in enumerate(products, 1):
                row = {key: value for key, value in item.items() if key in product_cols}
                if row.get("name"):
                    cols = list(row)
                    marks = ", ".join("?" for _ in cols)
                    self.db.execute(
                        "INSERT INTO products (" + ", ".join(cols) + ") VALUES (" + marks + ")",
                        tuple(row[col] for col in cols)
                    )
                if index % 50 == 0 or index == len(products):
                    update_progress(f"Restoring products: {index:,} of {len(products):,}…", 1 + len(stores) + index)

            valid_ids = {int(item["id"]) for item in products if item.get("id") is not None}
            for index, item in enumerate(archives, 1):
                try:
                    product_id = int(item.get("product_id"))
                    if product_id not in valid_ids:
                        if index % 50 == 0 or index == len(archives):
                            update_progress(f"Restoring archive links: {index:,} of {len(archives):,}…", 1 + len(stores) + len(products) + index)
                        continue
                except (TypeError, ValueError):
                    if index % 50 == 0 or index == len(archives):
                        update_progress(f"Restoring archive links: {index:,} of {len(archives):,}…", 1 + len(stores) + len(products) + index)
                    continue
                row = {key: value for key, value in item.items() if key in archive_cols}
                if not row.get("product_id") or not row.get("path"):
                    if index % 50 == 0 or index == len(archives):
                        update_progress(f"Restoring archive links: {index:,} of {len(archives):,}…", 1 + len(stores) + len(products) + index)
                    continue
                cols = list(row)
                marks = ", ".join("?" for _ in cols)
                self.db.execute(
                    "INSERT INTO archives (" + ", ".join(cols) + ") VALUES (" + marks + ")",
                    tuple(row[col] for col in cols)
                )
                if index % 50 == 0 or index == len(archives):
                    update_progress(f"Restoring archive links: {index:,} of {len(archives):,}…", 1 + len(stores) + len(products) + index)

            progress.setLabelText("Committing restored catalogue…")
            QApplication.processEvents()
            self.db.commit_transaction()
            transaction_started = False
            progress.setValue(total)
            progress.setLabelText("Catalogue restore complete.")
            QApplication.processEvents()
            progress.close()
            progress = None

            self.refresh_all()
            self.refresh_stores()
            QMessageBox.information(
                self.ui, "Import Catalogue",
                f"Catalogue restored successfully.\n\nProducts in backup: {len(products)}\n"
                f"Archive links in backup: {len(archives)}\nStores in backup: {len(stores)}"
            )
        except InterruptedError:
            if transaction_started:
                self.db.rollback_transaction()
                transaction_started = False
            if progress is not None:
                progress.close()
                progress = None
            QMessageBox.information(
                self.ui, "Import Cancelled",
                "The catalogue restore was cancelled. The database changes were rolled back."
            )
        except Exception as exc:
            if transaction_started:
                try:
                    self.db.rollback_transaction()
                except Exception:
                    pass
            if progress is not None:
                progress.close()
            QMessageBox.critical(
                self.ui, "Import Catalogue Failed",
                "The catalogue could not be restored. Any database changes made during this "
                "restore were rolled back.\n\nDetails: " + str(exc)
            )

    def save_settings(self):
        # This button saves ordinary application preferences only. Database
        # options are committed exclusively by Save & Test DB.
        collected = self.collect_settings()
        database_keys = {
            "backend", "sqlite_path", "maria_host", "maria_port",
            "maria_user", "maria_password", "maria_database",
        }
        new = dict(self.settings)
        new.update({key: value for key, value in collected.items() if key not in database_keys})
        try:
            self._write_settings_file(new)
        except Exception as exc:
            QMessageBox.critical(self.ui, "Could not save settings", str(exc))
            return

        mode_changed = str(self.settings.get("catalogue_mode", "cms_only")) != str(
            new.get("catalogue_mode", "cms_only")
        )
        self.settings = new
        thumbnail_cache_directory.cache_clear()
        if mode_changed:
            self._installed_cms_names = None
            self._dim_manifest_number_cache = None
            self._manual_installation_status_cache = None
            self.refresh_all()
            if self._catalogue_mode() != "installer_only":
                self.preload_cms_installation_cache()
        self.ui.statusLabel.setText("Application settings saved.")
        QMessageBox.information(
            self.ui, "Settings saved",
            "Theme, catalogue data source and other application settings have been saved. "
            "Database options are saved separately with Save & Test DB."
        )

    def test_connection(self):
        # Save/test database configuration only; preserve the last saved theme,
        # catalogue mode and other application preferences.
        collected = self.collect_settings()
        database_keys = (
            "backend", "sqlite_path", "maria_host", "maria_port",
            "maria_user", "maria_password", "maria_database",
        )
        new = dict(self.settings)
        new.update({key: collected[key] for key in database_keys})
        new_db = None
        try:
            # Do not replace the live connection or persist anything until the
            # candidate connection and settings-file write have both succeeded.
            new_db = Database(new)
            self._write_settings_file(new)
        except Exception as exc:
            if new_db is not None:
                try:
                    new_db.close()
                except Exception:
                    pass
            QMessageBox.critical(self.ui, "Connection failed", str(exc))
            return

        old_db = self.db
        self.db = new_db
        self.settings = new
        try:
            old_db.close()
        except Exception:
            pass
        thumbnail_cache_directory.cache_clear()
        try:
            self.refresh_all()
            self.refresh_stores()
            self.backend_changed()
        except Exception as exc:
            QMessageBox.critical(
                self.ui, "Database connected; refresh failed",
                "The database connection and database settings were saved, but the UI refresh failed. "
                "Please report this message.\n\n" + str(exc)
            )
            return

        self.ui.statusLabel.setText("Database options saved and connection successful. Existing records are not migrated.")
        QMessageBox.information(
            self.ui, "Database connection successful",
            "Database options saved and connected successfully. Existing records in another backend are not copied."
        )

    def setup_table(self, table):
        table.setColumnCount(len(self.HEADERS))
        table.setHorizontalHeaderLabels(self.HEADERS)
        table.setColumnHidden(0, True)
        header = table.horizontalHeader()
        # Keep every visible column manually resizable, but give the table useful
        # starting widths so product names do not wrap into narrow strips on launch.
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(70)
        initial_widths = {
            1: 340,  # Product name
            2: 145,  # Creator
            3: 130,  # Store
            4: 105,  # Product ID
            5: 110,  # Type
            6: 150,  # Tags
            7: 110,  # Archives
        }
        for column, width in initial_widths.items():
            table.setColumnWidth(column, width)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSortingEnabled(False)
        header.setSortIndicatorShown(True)

    def display_store_name(self, value):
        """Resolve a legacy numeric Stores-table ID for presentation only."""
        raw = str(value or "").strip()
        if not raw:
            return ""
        if raw.lstrip("+-").isdigit():
            try:
                matches = self.db.rows("SELECT name FROM stores WHERE id=? LIMIT 1", (int(raw),))
                if matches and matches[0]["name"]:
                    return str(matches[0]["name"])
            except Exception:
                pass
        return raw

    def _store_lookup_maps(self, rows=None):
        """Build local-ID and prefix lookups without querying once per product."""
        rows = rows if rows is not None else self.db.rows("SELECT id,name,prefix FROM stores")
        by_id = {}
        prefix_candidates = {}
        for row in rows:
            name = str(row["name"] or "").strip()
            if not name:
                continue
            by_id[str(row["id"])] = name
            prefix = normalise_store_text(row["prefix"])
            if prefix:
                prefix_candidates.setdefault(prefix, set()).add(name)
        # A duplicated prefix is ambiguous; do not guess which store owns a product.
        by_prefix = {
            prefix: next(iter(names))
            for prefix, names in prefix_candidates.items()
            if len(names) == 1
        }
        return by_id, by_prefix

    def display_product_store(self, product, lookup_maps=None):
        """Resolve product store IDs using its configured store prefix when available."""
        raw = str(product["store"] or "").strip()
        prefix = normalise_store_text(product["store_prefix"])
        by_id, by_prefix = lookup_maps or self._store_lookup_maps()

        # A configured prefix is the strongest clue when older imports stored a
        # numeric store ID instead of the actual store name.
        is_store_id = bool(raw) and raw.lstrip("+-").isdigit()
        if prefix and prefix in by_prefix and (not raw or is_store_id):
            return by_prefix[prefix]
        if is_store_id:
            # Use the lookup map first, then query the Stores table directly. This
            # also handles signed IDs such as the special LOCAL USER store (-10).
            return by_id.get(raw) or self.display_store_name(raw)
        if raw:
            return raw
        return by_prefix.get(prefix, "")

    def _load_catalogue_tag_cache(self):
        """Read all CMS and user tags once for fast main-table rendering."""
        if self._catalogue_tag_cache is not None:
            return self._catalogue_tag_cache

        metadata_db_path = (
            Path(self.settings.get("sqlite_path") or DEFAULT_DB).expanduser().parent
            if self.settings.get("backend", "SQLite") == "SQLite" else APP_DIR
        ) / "metadata.sqlite3"
        cache = {}
        rejected_tags = {}
        user_tags = {}
        if metadata_db_path.is_file():
            connection = None
            try:
                connection = sqlite3.connect(str(metadata_db_path))
                for product_key, tag in connection.execute(
                    "SELECT product_key, tag FROM tag_review_decisions WHERE decision='rejected'"
                ).fetchall():
                    rejected_tags.setdefault(str(product_key), set()).add(str(tag).casefold())
                user_tag_rows = connection.execute(
                    "SELECT product_key, tag FROM user_tags ORDER BY product_key, tag COLLATE NOCASE"
                ).fetchall()
                for product_key, tag in user_tag_rows:
                    user_tags.setdefault(str(product_key), set()).add(str(tag).casefold())
                rows = connection.execute(
                    """SELECT product_key, tag FROM (
                           SELECT k.product_key, k.keyword AS tag
                           FROM cms_keywords k
                           LEFT JOIN tag_review_decisions rd
                             ON rd.product_key = k.product_key AND rd.tag = k.keyword COLLATE NOCASE
                           WHERE rd.decision IS NULL OR rd.decision != 'rejected'
                           UNION
                           SELECT product_key, tag FROM user_tags
                       )
                       ORDER BY product_key, tag COLLATE NOCASE"""
                ).fetchall()
                for product_key, tag in rows:
                    key = str(product_key or "").strip()
                    value = " ".join(str(tag or "").split()).strip()
                    # Keep technical CMS labels out of the main catalogue's Tags column.
                    # The same exclusions are applied to tags stored directly on products.
                    if key and value and value.casefold() not in {"default", "artist", "weblinks", "web links", "documents"} and not re.search(r"\.(duf|dsa|dbe|ds|pz2)$", value.casefold()):
                        cache.setdefault(key, []).append(value)
            except sqlite3.Error:
                # The main catalogue remains usable if optional metadata is unavailable.
                cache = {}
            finally:
                if connection is not None:
                    connection.close()
        self._catalogue_tag_cache = cache
        self._catalogue_rejected_tags = rejected_tags
        self._catalogue_user_tags = user_tags
        return cache

    def _display_tags_for_product(self, rowdata):
        """Combine catalogue, CMS and user tags while respecting explicit rejections."""
        values = []
        seen = set()
        cache = self._load_catalogue_tag_cache()
        token = str(rowdata["store_product_id"] or "").strip()
        keys = ([f"daz:{token}"] if token else []) + [f"catalogue:{int(rowdata['id'])}"]
        rejected = set()
        explicit_user_tags = set()
        for key in keys:
            rejected.update(getattr(self, "_catalogue_rejected_tags", {}).get(key, set()))
            explicit_user_tags.update(getattr(self, "_catalogue_user_tags", {}).get(key, set()))
        # A user may deliberately add a tag with the same wording as a rejected
        # CMS suggestion. Their explicit tag wins; the rejection only suppresses
        # the CMS/legacy copy, not the user's own tag.
        rejected.difference_update(explicit_user_tags)

        def add(value):
            tag = " ".join(str(value or "").split()).strip()
            if tag and tag.casefold() not in rejected and tag.casefold() not in seen:
                seen.add(tag.casefold())
                values.append(tag)

        # The legacy products.tags field can contain stale CMS suggestions. A
        # persisted rejection must take priority over those older copies too.
        for tag in self._split_product_tags(rowdata["tags"]):
            add(tag)
        for key in keys:
            for tag in cache.get(key, []):
                add(tag)
        return ", ".join(values)

    def fill_table(self, table, rows):
        # Disable sorting while rows/cells are populated so columns cannot become
        # temporarily misaligned as Qt reorders partially-filled rows.
        table.setSortingEnabled(False)
        self.setup_table(table)
        table.setRowCount(0)

        # Fetch archive counts in one query instead of issuing a separate SQL query
        # for every product. Startup and refresh were becoming slow on large catalogues
        # because this method is also used to populate the main product table.
        archive_counts = {}
        if rows:
            counts = self.db.rows(
                "SELECT product_id, COUNT(*) AS archive_count FROM archives GROUP BY product_id"
            )
            archive_counts = {int(item["product_id"]): int(item["archive_count"]) for item in counts}

        store_maps = self._store_lookup_maps()
        for rowdata in rows:
            r = table.rowCount()
            table.insertRow(r)
            pid = int(rowdata["id"])
            archive_count = archive_counts.get(pid, 0)
            display_tags = self._display_tags_for_product(rowdata)
            values = [pid, rowdata["name"], rowdata["creator"], self.display_product_store(rowdata, store_maps),
                      rowdata["store_product_id"], rowdata["category"], display_tags,
                      f"{archive_count} file(s)"]
            for c, val in enumerate(values):
                item = SortableTableWidgetItem("" if val is None else str(val))
                if c == 6:
                    item.setToolTip(display_tags)
                if c == 0:
                    item.setData(Qt.ItemDataRole.UserRole, pid)
                elif c == 7:
                    item.setData(Qt.ItemDataRole.UserRole, archive_count)
                table.setItem(r, c, item)
        table.resizeRowsToContents()
        table.setSortingEnabled(True)

    def _dim_manifest_numbers(self):
        """Return product numbers from manifests whose prefixes are configured in Stores."""
        cached = getattr(self, "_dim_manifest_number_cache", None)
        if cached is not None:
            return cached
        root = Path(self.settings.get(
            "dim_manifest_root",
            r"C:\Users\Public\Documents\DAZ 3D\InstallManager\ManifestFiles",
        )).expanduser()
        # Store prefixes are user-configurable; never assume a particular store prefix.
        stores = self.db.rows("SELECT prefix FROM stores WHERE TRIM(prefix)<>''")
        prefixes = {
            str(row["prefix"] or "").strip().upper()
            for row in stores
            if str(row["prefix"] or "").strip()
        }
        numbers = set()
        if root.is_dir() and prefixes:
            try:
                for manifest_path in root.glob("*.dsx"):
                    parsed = self.parse_installer_stem(manifest_path.stem)
                    if parsed and parsed["prefix"] in prefixes:
                        numbers.add(parsed["number"])
            except OSError:
                numbers = set()
        self._dim_manifest_number_cache = numbers
        return numbers

    def _has_dim_manifest(self, product):
        """Return whether a matching DIM manifest exists for this product.

        In CMS Only mode, the DIM manifest is the installation evidence:
        DAZ CMS can retain product records after the product has been
        uninstalled. Products without a matching manifest are not installed.
        """
        token = self.numeric_product_id(
            product["store_product_id"] if "store_product_id" in product.keys() else ""
        )
        return bool(token and token in self._dim_manifest_numbers())

    def product_is_installed_for_collection(self, product):
        """Classify retained product records for Catalogue versus Product Collection."""
        mode = self._catalogue_mode()
        if mode == "installer_only":
            return self.get_manual_installation_status(product) == 1

        has_cms_identity = (
            bool(str(product["cms_guid"] or "").strip())
            if "cms_guid" in product.keys() else False
        )
        if not has_cms_identity:
            return False

        # A retained CMS name is not proof of installation. The matching DIM
        # manifest is the installation signal, regardless of the CMS store row.
        return self._has_dim_manifest(product)

    def installed_products(self):
        return [row for row in self.all_products() if self.product_is_installed_for_collection(row)]

    def collection_products(self):
        return [row for row in self.all_products() if not self.product_is_installed_for_collection(row)]

    def refresh_product_collection(self):
        rows = self.collection_products()
        self.fill_table(self.ui.collectionProductsTable, rows)
        self.ui.collectionRecordCountLabel.setText(f"{len(rows)} products")
        self._collection_rows = rows
        self.result_rows["collection"] = list(rows)
        if self.view_stacks["collection"][0].currentIndex() == 1:
            self.populate_thumbnail_grid("collection")

    def search_product_collection(self):
        term = self.ui.collectionSearchEdit.text().strip().casefold()
        rows = self.collection_products()
        if term:
            metadata_keys = self._metadata_search_keys(term)
            rows = [
                row for row in rows
                if term in " ".join(
                    str(row[key] or "") for key in
                    ("name", "creator", "store", "store_product_id", "category", "tags")
                ).casefold()
                or self._row_matches_metadata_keys(row, metadata_keys)
            ]
        self.fill_table(self.ui.collectionProductsTable, rows)
        self.ui.collectionRecordCountLabel.setText(f"{len(rows)} matching products")
        self._collection_rows = rows
        self.result_rows["collection"] = list(rows)
        if self.view_stacks["collection"][0].currentIndex() == 1:
            self.populate_thumbnail_grid("collection")

    def clear_product_collection_search(self):
        self.ui.collectionSearchEdit.clear()
        self.refresh_product_collection()

    def all_products(self):
        # LOCAL USER is a synthetic DAZ CMS entry, not a catalogue product.
        # Keep every other product record so uninstalling never deletes catalogue data.
        return self.db.rows(
            "SELECT * FROM products WHERE UPPER(TRIM(name)) <> 'LOCAL USER' ORDER BY name COLLATE NOCASE"
        )

    def refresh_all(self):
        # Keep the details pane tied to the same product while the table is rebuilt.
        # Re-populating the table can clear its selection, so the selection-change
        # signal alone is not enough to refresh the pane after tag edits.
        selected_details_id = getattr(self, "current_details_product_id", None)

        # Refresh sidecar metadata and installation-status caches once per full page refresh.
        self._catalogue_tag_cache = None
        self._manual_installation_status_cache = None
        # DIM manifests can be added or removed while the app is running.
        # Re-read them so Refresh immediately reclassifies installed products.
        self._dim_manifest_number_cache = None
        rows = self.installed_products()
        self.fill_table(self.ui.productsTable, rows)
        self.display_results("catalogue", rows)
        self.ui.recordCountLabel.setText(f"{len(rows)} products")
        self.refresh_product_collection()
        current = self.ui.categoryCombo.currentText()
        self.load_cms_category_cache()
        self.ui.categoryCombo.blockSignals(True)
        self.ui.categoryCombo.clear()
        self.ui.categoryCombo.addItem("All Categories")
        self.ui.categoryCombo.addItems(self._cms_main_types)
        if current:
            self.ui.categoryCombo.setCurrentText(current)
        self.ui.categoryCombo.blockSignals(False)
        self.refresh_browse_subtypes(rows)
        self.refresh_stores()
        self.backend_changed()
        tags_controller = getattr(self, "tags_tab_controller", None)
        if tags_controller is not None:
            tags_controller.refresh_products()

        # Reload the details from the database/cache even if the same product remains
        # selected (or table rebuilding cleared the selection event).
        if selected_details_id is not None and any(
            str(row["id"]) == str(selected_details_id) for row in rows
        ):
            self.show_product_details(selected_details_id)

        selected_collection_details_id = getattr(
            self, "current_collection_details_product_id", None
        )
        if selected_collection_details_id is not None and any(
            str(row["id"]) == str(selected_collection_details_id)
            for row in self._collection_rows
        ):
            self.show_collection_product_details(selected_collection_details_id)

    def _metadata_search_keys(self, term):
        """Return metadata product keys whose CMS categories/keywords or manual tags match."""
        metadata_db_path = (
            Path(self.settings.get("sqlite_path") or DEFAULT_DB).expanduser().parent
            if self.settings.get("backend", "SQLite") == "SQLite" else APP_DIR
        ) / "metadata.sqlite3"
        if not metadata_db_path.is_file() or not term:
            return set()
        connection = None
        try:
            connection = sqlite3.connect(str(metadata_db_path))
            like = f"%{term}%"
            rows = connection.execute(
                """SELECT k.product_key FROM cms_keywords k
                   LEFT JOIN tag_review_decisions rd
                     ON rd.product_key = k.product_key AND rd.tag = k.keyword COLLATE NOCASE
                   WHERE k.keyword LIKE ? COLLATE NOCASE
                     AND (rd.decision IS NULL OR rd.decision != 'rejected')
                   UNION SELECT product_key FROM user_tags WHERE tag LIKE ? COLLATE NOCASE
                   UNION SELECT product_key FROM cms_category_paths WHERE category_path LIKE ? COLLATE NOCASE""",
                (like, like, like),
            ).fetchall()
            return {str(row[0]) for row in rows}
        except sqlite3.Error:
            return set()
        finally:
            if connection is not None:
                connection.close()

    def _row_matches_metadata_keys(self, row, keys):
        token = str(row["store_product_id"] or "").strip()
        return (bool(token) and f"daz:{token}" in keys) or f"catalogue:{int(row['id'])}" in keys

    def search_catalogue(self):
        term = self.ui.catalogueSearchEdit.text().strip()
        if not term:
            rows = self.installed_products()
            self.display_results("catalogue", rows)
            self.ui.recordCountLabel.setText(f"{len(rows)} products")
            return
        like = f"%{term}%"
        rows = self.db.rows("""SELECT DISTINCT p.* FROM products p LEFT JOIN archives a ON a.product_id=p.id
            WHERE (p.name LIKE ? OR p.creator LIKE ? OR p.store LIKE ? OR p.category LIKE ?
            OR p.tags LIKE ? OR p.store_product_id LIKE ? OR a.path LIKE ?)
            ORDER BY p.name COLLATE NOCASE""",
            (like, like, like, like, like, like, like))
        rows = [row for row in rows if self.product_is_installed_for_collection(row)]
        found_ids = {int(row["id"]) for row in rows}
        metadata_keys = self._metadata_search_keys(term)
        if metadata_keys:
            for row in self.installed_products():
                if int(row["id"]) not in found_ids and self._row_matches_metadata_keys(row, metadata_keys):
                    rows.append(row)
                    found_ids.add(int(row["id"]))
            rows.sort(key=lambda row: str(row["name"] or "").casefold())
        self.display_results("catalogue", rows)
        self.ui.recordCountLabel.setText(f"{len(rows)} matching products")

    def clear_catalogue_search(self):
        self.ui.catalogueSearchEdit.clear()
        self.refresh_all()

    def advanced_search(self):
        fields = [
            ("name", self.ui.advNameEdit.text()), ("creator", self.ui.advCreatorEdit.text()),
            ("store", self.ui.advStoreEdit.text()), ("category", self.ui.advCategoryEdit.text()),
            ("tags", self.ui.advTagsEdit.text()), ("store_product_id", self.ui.advProductIdEdit.text())
        ]
        where, params = [], []
        for col, value in fields:
            if not value.strip():
                continue
            like = f"%{value.strip()}%"
            if col == "tags":
                metadata_keys = self._metadata_search_keys(value.strip())
                metadata_ids = [
                    int(row["id"]) for row in self.all_products()
                    if self._row_matches_metadata_keys(row, metadata_keys)
                ] if metadata_keys else []
                if metadata_ids:
                    placeholders = ",".join("?" for _ in metadata_ids)
                    where.append(f"(p.tags LIKE ? OR p.id IN ({placeholders}))")
                    params.extend([like, *metadata_ids])
                else:
                    where.append("p.tags LIKE ?")
                    params.append(like)
            else:
                where.append(f"p.{col} LIKE ?")
                params.append(like)
        archive = self.ui.advArchiveEdit.text().strip()
        if archive:
            where.append("EXISTS (SELECT 1 FROM archives a WHERE a.product_id=p.id AND a.path LIKE ?)")
            params.append(f"%{archive}%")
        if not where:
            self.fill_table(self.ui.advancedResultsTable, [])
            if hasattr(self, "advancedImages"): self.advancedImages.clear()
            return
        sql = "SELECT p.* FROM products p WHERE " + " AND ".join(where)
        sql += " ORDER BY p.name COLLATE NOCASE"
        rows = [row for row in self.db.rows(sql, params) if self.product_is_installed_for_collection(row)]
        self.display_results("advanced", rows)

    def clear_advanced(self):
        for name in ("advNameEdit", "advCreatorEdit", "advStoreEdit", "advCategoryEdit", "advTagsEdit", "advProductIdEdit", "advArchiveEdit"):
            getattr(self.ui, name).clear()
        self.fill_table(self.ui.advancedResultsTable, [])
        if "advanced" in self.view_stacks: self.view_stacks["advanced"][1].clear()

    @staticmethod
    def _split_product_tags(value):
        """Split catalogue tags and omit technical/noise labels from display."""
        invalid = {"default", "artist", "weblinks", "web links"}
        return [
            part.strip()
            for part in re.split(r"[,;]", str(value or ""))
            if part.strip()
            and part.strip().casefold() not in invalid
            and not re.search(r"\.(duf|dsa|dbe|ds|pz2)$", part.strip().casefold())
        ]

    @staticmethod
    def _browse_normalise_label(value):
        """Normalise a known category/tag label for taxonomy alias matching."""
        return re.sub(r"[^a-z0-9]+", "", str(value or "").casefold())

    def load_cms_category_cache(self):
        """Load only DAZ CMS category paths allowed by the user's root category list."""
        metadata_db_path = (
            Path(self.settings.get("sqlite_path") or DEFAULT_DB).expanduser().parent
            if self.settings.get("backend", "SQLite") == "SQLite"
            else APP_DIR
        ) / "metadata.sqlite3"
        paths_by_token = {}
        paths_by_name = {}
        approved_paths = {}
        from reference_data import load_reference_data
        for raw_path in load_reference_data().categories:
            parts = [part.strip() for part in raw_path.replace("\\", "/").split("/") if part.strip()]
            if not parts:
                continue
            label = "/".join(parts)
            normalised_parts = list(parts)
            while normalised_parts and normalised_parts[0].casefold() in {"default", "content"}:
                normalised_parts.pop(0)
            approved_paths["/".join(normalised_parts).casefold()] = label
        if metadata_db_path.is_file():
            connection = None
            try:
                connection = sqlite3.connect(str(metadata_db_path))
                rows = connection.execute(
                    """SELECT pm.cms_token, pm.product_name, cp.category_path
                       FROM product_metadata pm
                       JOIN cms_category_paths cp ON cp.product_key = pm.product_key
                       WHERE cp.category_path IS NOT NULL AND trim(cp.category_path) <> ''
                       ORDER BY pm.cms_token, pm.product_name COLLATE NOCASE,
                                cp.category_path COLLATE NOCASE"""
                ).fetchall()
                for token, product_name, category_path in rows:
                    token = str(token or "").strip()
                    name = " ".join(str(product_name or "").split())
                    path = str(category_path or "").strip()
                    if not path:
                        continue
                    parts = [part.strip() for part in path.replace("\\", "/").split("/") if part.strip()]
                    while parts and parts[0].casefold() in {"default", "content"}:
                        parts.pop(0)
                    normalised_path = "/".join(parts).casefold()
                    # Ignore any legacy or unfiltered CMS path not explicitly present in the user's list.
                    if normalised_path not in approved_paths:
                        continue
                    path = approved_paths[normalised_path]
                    if token:
                        paths_by_token.setdefault(token, []).append(path)
                    if name:
                        paths_by_name.setdefault(name.casefold(), []).append(path)
            except sqlite3.Error:
                paths_by_token = {}
                paths_by_name = {}
            finally:
                if connection is not None:
                    connection.close()

        self._cms_category_paths_by_token = {
            key: sorted(set(values), key=str.casefold) for key, values in paths_by_token.items()
        }
        self._cms_category_paths_by_name = {
            key: sorted(set(values), key=str.casefold) for key, values in paths_by_name.items()
        }
        # Browse menus come from the user's complete approved hierarchy, not only
        # categories currently attached to products in the CMS cache.
        self._browse_approved_paths = sorted(set(approved_paths.values()), key=str.casefold)
        self._cms_main_types = sorted(
            {
                self._browse_display_main(path.split("/", 1)[0])
                for path in self._browse_approved_paths
            },
            key=str.casefold,
        )

        # The user's root list is authoritative for the catalogue's stored Type field too.
        # Clear legacy/imported types that are not one of the approved root categories.
        approved_roots = set()
        # Include roots from the full user list, even if no current product uses one.
        from reference_data import load_reference_data
        for raw_path in load_reference_data().categories:
            cleaned = "/".join(
                part.strip() for part in raw_path.replace("\\", "/").split("/") if part.strip()
            )
            if cleaned:
                root = cleaned.split("/", 1)[0]
                approved_roots.add(root.casefold())
                # Display aliases such as Wardrobe -> Clothing are also valid
                # stored types and must not be blanked during refresh.
                approved_roots.add(self._browse_display_main(root).casefold())
        if approved_roots:
            try:
                # Installer-matched products may have user-defined folder Types that are
                # intentionally outside the DAZ root taxonomy. Avoid resolving every path
                # during each UI refresh; only clear invalid CMS-only Types.
                installer_product_ids = {
                    str(row["product_id"])
                    for row in self.db.rows("SELECT DISTINCT product_id FROM archives")
                }
                existing_categories = self.db.rows(
                    "SELECT id, category FROM products WHERE category IS NOT NULL AND trim(category)<>''"
                )
                for product in existing_categories:
                    current_type = str(product["category"] or "").strip()
                    if (current_type and current_type.casefold() not in approved_roots
                            and str(product["id"]) not in installer_product_ids):
                        self.db.execute("UPDATE products SET category='' WHERE id=?", (product["id"],))
            except Exception:
                # Keep the catalogue usable if a non-SQLite backend has a different schema.
                pass

    @staticmethod
    def _browse_display_main(value):
        """Use a friendly label for the legacy DAZ Wardrobe root."""
        return "Clothing" if str(value or "").strip().casefold() == "wardrobe" else str(value or "").strip()

    @staticmethod
    def _browse_path_parts(path):
        """Split a category path while tolerating whitespace and legacy container roots."""
        parts = [part.strip() for part in str(path or "").replace("\\", "/").split("/") if part.strip()]
        while parts and parts[0].casefold() in {"default", "content"}:
            parts.pop(0)
        # These are navigation headings in the DAZ taxonomy, not useful filter levels.
        parts = [part for part in parts if part.casefold() not in {"by region", "by function"}]
        return parts

    def _browse_display_levels(self, path):
        parts = self._browse_path_parts(path)
        if not parts:
            return []
        parts[0] = self._browse_display_main(parts[0])
        # Three selectors are available. Preserve deeper source paths by joining
        # any remaining descendants into the third visible label.
        if len(parts) > 3:
            parts = parts[:2] + [ " / ".join(parts[2:]) ]
        return parts

    @staticmethod
    def _primary_allowed_category(category_paths):
        """Choose the most frequent allowed root category, with a stable tie-break."""
        counts = {}
        for path in category_paths or ():
            parts = MainWindow._browse_path_parts(path)
            if parts:
                root = MainWindow._browse_display_main(parts[0])
                counts[root] = counts.get(root, 0) + 1
        if not counts:
            return ""
        return sorted(counts, key=lambda value: (-counts[value], value.casefold()))[0]

    def _browse_paths_for_row(self, row):
        """Return approved category paths for this product only."""
        token = str(row["store_product_id"] or "").strip()
        paths = self._cms_category_paths_by_token.get(token, [])
        if not paths:
            name = " ".join(str(row["name"] or "").split()).casefold()
            paths = self._cms_category_paths_by_name.get(name, [])
        return paths

    def _browse_label_matches(self, left, right):
        return self._browse_normalise_label(left) == self._browse_normalise_label(right)

    def _browse_row_matches_main_type(self, row, main_type):
        if not main_type or main_type == "All Categories":
            return True
        return any(
            levels and self._browse_label_matches(levels[0], main_type)
            for levels in (self._browse_display_levels(path) for path in self._browse_paths_for_row(row))
        )

    def _browse_row_matches_subtype(self, row, main_type, subtype):
        if not subtype or subtype == "All Types":
            return True
        for path in self._browse_paths_for_row(row):
            levels = self._browse_display_levels(path)
            if len(levels) > 1 and self._browse_label_matches(levels[0], main_type) and self._browse_label_matches(levels[1], subtype):
                return True
        return False

    def _browse_row_matches_third_level(self, row, main_type, subtype, third_level):
        if not third_level or third_level == "All Sub Types":
            return True
        for path in self._browse_paths_for_row(row):
            levels = self._browse_display_levels(path)
            if (len(levels) > 2 and self._browse_label_matches(levels[0], main_type)
                    and self._browse_label_matches(levels[1], subtype)
                    and self._browse_label_matches(levels[2], third_level)):
                return True
        return False

    def refresh_browse_subtypes(self, rows=None):
        """Populate the second selector from every path in the approved root list."""
        selected_main = self.ui.categoryCombo.currentText()
        selected_subtype = self.ui.browseSubtypeCombo.currentText()
        subtype_labels = {}
        if selected_main and selected_main != "All Categories":
            for path in getattr(self, "_browse_approved_paths", []):
                levels = self._browse_display_levels(path)
                if len(levels) > 1 and self._browse_label_matches(levels[0], selected_main):
                    label = levels[1]
                    subtype_labels.setdefault(self._browse_normalise_label(label), label)
        subtypes = sorted(subtype_labels.values(), key=str.casefold)
        combo = self.ui.browseSubtypeCombo
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("All Types")
        combo.addItems(subtypes)
        if selected_subtype and combo.findText(selected_subtype) >= 0:
            combo.setCurrentText(selected_subtype)
        else:
            combo.setCurrentIndex(0)
        combo.blockSignals(False)
        self.refresh_browse_third_levels()

    def refresh_browse_third_levels(self):
        selected_main = self.ui.categoryCombo.currentText()
        selected_subtype = self.ui.browseSubtypeCombo.currentText()
        combo = self.ui.browseThirdLevelCombo
        selected_third = combo.currentText()
        labels = {}
        if selected_main and selected_main != "All Categories" and selected_subtype and selected_subtype != "All Types":
            for path in getattr(self, "_browse_approved_paths", []):
                levels = self._browse_display_levels(path)
                if (len(levels) > 2 and self._browse_label_matches(levels[0], selected_main)
                        and self._browse_label_matches(levels[1], selected_subtype)):
                    labels.setdefault(self._browse_normalise_label(levels[2]), levels[2])
        values = sorted(labels.values(), key=str.casefold)
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("All Sub Types")
        combo.addItems(values)
        combo.setEnabled(bool(values))
        if values and selected_third and combo.findText(selected_third) >= 0:
            combo.setCurrentText(selected_third)
        else:
            combo.setCurrentIndex(0)
        combo.blockSignals(False)

    def _browse_main_type_changed(self, *_args):
        self.ui.browseThirdLevelCombo.setCurrentIndex(0)
        self.refresh_browse_subtypes()
        self.browse_category()

    def _browse_subtype_changed(self, *_args):
        self.ui.browseThirdLevelCombo.setCurrentIndex(0)
        self.refresh_browse_third_levels()
        self.browse_category()

    def clear_browse_filters(self):
        self.ui.browseSearchEdit.clear()
        self.ui.categoryCombo.setCurrentIndex(0)
        self.ui.browseSubtypeCombo.setCurrentIndex(0)
        self.ui.browseThirdLevelCombo.setCurrentIndex(0)
        self.browse_category()

    def browse_category(self, *_args):
        cat = self.ui.categoryCombo.currentText()
        subtype = self.ui.browseSubtypeCombo.currentText()
        third_level = self.ui.browseThirdLevelCombo.currentText()
        term = self.ui.browseSearchEdit.text().strip().casefold()
        all_rows = self.installed_products()
        if cat and cat != "All Categories":
            all_rows = [row for row in all_rows if self._browse_row_matches_main_type(row, cat)]
        if subtype and subtype != "All Types":
            all_rows = [row for row in all_rows if self._browse_row_matches_subtype(row, cat, subtype)]
        if third_level and third_level != "All Sub Types":
            all_rows = [row for row in all_rows if self._browse_row_matches_third_level(row, cat, subtype, third_level)]
        if term:
            def searchable(row):
                return " ".join(str(row[key] or "") for key in
                                ("name", "creator", "store", "store_product_id", "category", "tags")).casefold()
            metadata_keys = self._metadata_search_keys(term)
            all_rows = [
                row for row in all_rows
                if term in searchable(row) or self._row_matches_metadata_keys(row, metadata_keys)
            ]
        rows = sorted(all_rows, key=lambda row: str(row["name"] or "").casefold())
        self.display_results("browse", rows)

    def add_product_tab(self):
        # Reuse the existing Designer product form inside a main-window tab.
        self.addProductTab = self.ui.addProductTab
        layout = self.addProductTab.layout()
        self.add_form = ProductDialog(self.db, self.ui)
        self.add_form.main_window = self
        self.add_form.ui.main_controller = self
        self.add_form.ui.setWindowFlags(Qt.Widget)
        self.add_form.ui.cancelButton.clicked.disconnect()
        self.add_form.ui.cancelButton.setText("Clear Form")
        self.add_form.ui.cancelButton.clicked.connect(self.clear_add_form)
        self.add_form.embedded = True
        layout.addWidget(self.add_form.ui)

    def clear_add_form(self):
        self.add_form.product_id = None
        self.add_form.archives = []
        self.add_form.refresh_archives()
        for widget in (self.add_form.ui.productNameEdit, self.add_form.ui.creatorEdit,
                       self.add_form.ui.storeEdit, self.add_form.ui.storeProductIdEdit,
                       self.add_form.ui.storePrefixEdit, self.add_form.ui.categoryEdit,
                       self.add_form.ui.tagsEdit, self.add_form.ui.thumbnailPathEdit):
            widget.clear()
        self.add_form.ui.descriptionEdit.clear()

    def load_designer_tabs(self):
        """Replace main-window placeholders with independently editable Designer forms."""
        tab_specs = (
            ("dazCMSTab", "dazCMSTab.ui", "Daz CMS Installs"),
            ("productCatalogueTab", "ProductCatalogueTab.ui", "Product Catalogue"),
            ("advancedSearchTab", "AdvancedSearchTab.ui", "Advanced Search"),
            ("browseTab", "BrowseByTypeTab.ui", "Category Browser"),
            ("settingsTab", "SettingsTab.ui", "Settings"),
        )
        selected_index = self.ui.mainTabs.currentIndex()
        for object_name, filename, title in tab_specs:
            placeholder = self.ui.findChild(QWidget, object_name)
            index = self.ui.mainTabs.indexOf(placeholder) if placeholder is not None else -1
            if index < 0:
                raise RuntimeError(
                    f"MainWindow.ui is missing the {title} tab placeholder ({object_name})."
                )
            tab = load_ui(filename)
            self.ui.mainTabs.removeTab(index)
            self.ui.mainTabs.insertTab(index, tab, title)
            placeholder.deleteLater()
            # Keep existing controller references working while the actual layouts
            # live in their own Designer files. A visual edit no longer requires
            # changing every self.ui.<widget> reference throughout this module.
            setattr(self.ui, object_name, tab)
            for child in tab.findChildren(QWidget):
                child_name = child.objectName()
                if child_name:
                    setattr(self.ui, child_name, child)
        self.ui.mainTabs.setCurrentIndex(
            max(0, min(selected_index, self.ui.mainTabs.count() - 1))
        )

    def add_cms_import_tab(self):
        """Load the Designer-built DAZ CMS import tab and connect its behaviour."""
        # Replace the Designer placeholder instead of appending a duplicate tab.
        placeholder = self.ui.dazCmsImprtTab
        index = self.ui.mainTabs.indexOf(placeholder)
        if index < 0:
            raise RuntimeError("MainWindow.ui is missing the DAZ CMS Import tab placeholder.")
        self.cmsTab = load_ui("CMSImportTab.ui")
        self.ui.mainTabs.removeTab(index)
        self.ui.mainTabs.insertTab(index, self.cmsTab, "DAZ CMS Import")
        placeholder.deleteLater()
        self.ui.dazCmsImprtTab = self.cmsTab

        # Resolve widgets by their stable Designer object names. Keep application
        # behaviour here; the form's layout and visual properties live in the .ui.
        def widget(widget_type, name):
            result = self.cmsTab.findChild(widget_type, name)
            if result is None:
                raise RuntimeError(f"CMSImportTab.ui is missing required widget: {name}")
            return result

        self.cmsHostEdit = widget(QLineEdit, "cmsHostEdit")
        self.cmsPortControl = widget(QWidget, "cmsPortControl")
        self.cmsPortEdit = widget(QLineEdit, "cmsPortEdit")
        self.cmsPortDecreaseButton = widget(QToolButton, "cmsPortDecreaseButton")
        self.cmsPortIncreaseButton = widget(QToolButton, "cmsPortIncreaseButton")
        self.cmsDatabaseEdit = widget(QLineEdit, "cmsDatabaseEdit")
        self.cmsSchemaEdit = widget(QLineEdit, "cmsSchemaEdit")
        self.cmsUserEdit = widget(QLineEdit, "cmsUserEdit")
        self.cmsPasswordEdit = widget(QLineEdit, "cmsPasswordEdit")
        self.cmsSaveButton = widget(QPushButton, "cmsSaveButton")
        self.cmsTestButton = widget(QPushButton, "cmsTestButton")
        self.cmsImportButton = widget(QPushButton, "cmsImportButton")
        self.cmsUpdateButton = widget(QPushButton, "cmsUpdateButton")
        self.cmsSummary = widget(QLabel, "cmsSummary")
        self.cmsReport = widget(QTableWidget, "cmsReport")

        self.cmsHostEdit.setText(str(self.settings.get("cms_host", "localhost")))
        try:
            cms_port = max(1, min(65535, int(self.settings.get("cms_port", 17237))))
        except (TypeError, ValueError):
            cms_port = 17237
        self.cmsPortEdit.setText(str(cms_port))
        self.cmsPortEdit.setValidator(QIntValidator(1, 65535, self.cmsPortEdit))
        self.cmsPortEdit.setMaxLength(5)
        self.cmsDatabaseEdit.setText(str(self.settings.get("cms_database", "Content")))
        self.cmsSchemaEdit.setText(str(self.settings.get("cms_schema", "dzcontent")))
        self.cmsUserEdit.setText(str(self.settings.get("cms_user", "dzcms")))
        self.cmsPasswordEdit.setText(str(self.settings.get("cms_password", "")))

        self.cmsPortDecreaseButton.clicked.connect(lambda: self.adjust_cms_port(-1))
        self.cmsPortIncreaseButton.clicked.connect(lambda: self.adjust_cms_port(1))
        self.cmsSaveButton.clicked.connect(self.save_cms_settings)
        self.cmsTestButton.clicked.connect(self.test_cms_connection)
        self.cmsImportButton.clicked.connect(lambda: self.import_cms_products(update_only=False))
        self.cmsUpdateButton.clicked.connect(lambda: self.import_cms_products(update_only=True))

        # These table sizing details are configured in code because QTableWidget's
        # per-section header sizing is not fully represented in Designer.
        self.cmsReport.setSortingEnabled(True)
        self.cmsReport.horizontalHeader().setSortIndicatorShown(True)
        self.cmsReport.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.cmsReport.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        cms_header = self.cmsReport.horizontalHeader()
        cms_header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        cms_header.setStretchLastSection(False)
        cms_header.setMinimumSectionSize(55)
        self.cmsReport.setColumnWidth(0, 260)
        self.cmsReport.setColumnWidth(1, 100)
        self.cmsReport.setColumnWidth(2, 360)
        self.cmsReport.setColumnWidth(3, 160)

    def cms_port_value(self):
        try:
            return max(1, min(65535, int(self.cmsPortEdit.text().strip())))
        except (TypeError, ValueError):
            return 17237

    def adjust_cms_port(self, delta):
        self.cmsPortEdit.setText(
            str(max(1, min(65535, self.cms_port_value() + delta)))
        )

    def save_cms_settings(self):
        try:
            self.settings.update({
                "cms_host": self.cmsHostEdit.text().strip() or "localhost",
                "cms_port": self.cms_port_value(),
                "cms_database": self.cmsDatabaseEdit.text().strip() or "Content",
                "cms_schema": self.cmsSchemaEdit.text().strip() or "dzcontent",
                "cms_user": self.cmsUserEdit.text().strip() or "dzcms",
                "cms_password": self.cmsPasswordEdit.text(),
            })
            SETTINGS_FILE.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
            self.cmsSummary.setText("DAZ CMS connection settings saved locally.")
        except Exception as exc:
            QMessageBox.critical(self.ui, "Could not save CMS settings", str(exc))

    def cms_connection_values(self):
        return {
            "host": self.cmsHostEdit.text().strip() or "localhost",
            "port": self.cms_port_value(),
            "dbname": self.cmsDatabaseEdit.text().strip() or "Content",
            "user": self.cmsUserEdit.text().strip() or "dzcms",
            "password": self.cmsPasswordEdit.text(),
            "options": "-c default_transaction_read_only=on",
            "connect_timeout": 8,
        }

    def _connect_readonly_cms_once(self, psycopg2):
        """Open and verify a read-only connection without attempting server startup."""
        conn = psycopg2.connect(**self.cms_connection_values())
        try:
            conn.set_session(readonly=True, autocommit=False)
            # Fail closed if the server did not establish a read-only transaction.
            with conn.cursor() as cur:
                cur.execute("SHOW default_transaction_read_only")
                value = cur.fetchone()[0]
                if str(value).lower() not in ("on", "true", "1"):
                    raise RuntimeError("PostgreSQL did not confirm read-only mode; connection aborted.")
            return conn
        except Exception:
            conn.close()
            raise

    def _cms_cluster_paths(self):
        """Discover the DAZ CMS cluster using the current Windows user's AppData path.

        The user-specific directory is derived from APPDATA/home; no account name or
        PostgreSQL installation path is hard-coded. A saved override supports custom
        DAZ CMS cluster locations.
        """
        configured = str(self.settings.get("cms_data_dir", "") or "").strip()
        if configured:
            data_dir = Path(configured).expanduser()
        else:
            appdata = os.environ.get("APPDATA")
            base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
            data_dir = base / "DAZ 3D" / "cms" / "ContentCluster"

        opts_file = data_dir / "postmaster.opts"
        if not opts_file.is_file():
            raise RuntimeError(
                "Could not find the DAZ CMS startup details (postmaster.opts) at "
                f"{opts_file}. Check the CMS installation or configure its data directory."
            )

        try:
            opts_text = opts_file.read_text(encoding="utf-8", errors="replace")
            # PostgreSQL's Windows postmaster.opts may leave the executable path
            # unquoted even when it contains spaces, while quoting the remaining args.
            # shlex.split() then incorrectly turns "C:/Program Files/..." into
            # separate tokens. Extract the executable through its .exe suffix first,
            # then parse the remaining arguments normally.
            executable_match = re.match(r'^\s*(.+?\.exe)(?=\s|$)', opts_text, flags=re.IGNORECASE)
            if executable_match:
                executable_text = executable_match.group(1).strip().strip('"')
                remaining_text = opts_text[executable_match.end():]
                args = [executable_text] + shlex.split(remaining_text, posix=True)
            else:
                args = shlex.split(opts_text, posix=True)
        except OSError as exc:
            raise RuntimeError(f"Could not read DAZ CMS startup details: {exc}") from exc
        if len(args) < 3:
            raise RuntimeError("The DAZ CMS postmaster.opts file does not contain a usable startup command.")

        executable = Path(args[0]).expanduser()
        data_arg = None
        for index, arg in enumerate(args[1:], start=1):
            if arg == "-D" and index + 1 < len(args):
                data_arg = args[index + 1]
                break
            if arg.startswith("-D") and len(arg) > 2:
                data_arg = arg[2:]
                break
        if not data_arg:
            raise RuntimeError("Could not find PostgreSQL's -D data-directory argument in postmaster.opts.")

        recorded_data_dir = Path(data_arg).expanduser()
        # The recorded command is authoritative for the data directory, but an explicit
        # setting remains useful for non-standard installations and stale opts files.
        if not recorded_data_dir.is_dir():
            raise RuntimeError(f"The DAZ CMS data directory does not exist: {recorded_data_dir}")
        if not executable.is_file():
            raise RuntimeError(f"The PostgreSQL executable recorded by DAZ CMS was not found: {executable}")
        if not (recorded_data_dir / "PG_VERSION").is_file():
            raise RuntimeError(f"The selected directory does not look like a PostgreSQL cluster: {recorded_data_dir}")
        return executable, recorded_data_dir

    def _start_daz_cms_if_stopped(self):
        """Start the existing DAZ CMS cluster only when its PID file is absent."""
        configured = str(self.settings.get("cms_data_dir", "") or "").strip()
        if configured:
            discovery_dir = Path(configured).expanduser()
        else:
            appdata = os.environ.get("APPDATA")
            base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
            discovery_dir = base / "DAZ 3D" / "cms" / "ContentCluster"

        pid_file = discovery_dir / "postmaster.pid"
        if pid_file.exists():
            raise RuntimeError(
                "The DAZ CMS postmaster.pid file exists, but the database connection failed. "
                "To avoid starting a second PostgreSQL instance, the catalogue has not launched another server. "
                "Close DAZ Studio and DIM, wait for the CMS to stop, then retry; if the problem persists, "
                "check the CMS installation."
            )

        executable, data_dir = self._cms_cluster_paths()
        # Do not start a different cluster if postmaster.opts points elsewhere.
        if data_dir.resolve() != discovery_dir.resolve():
            raise RuntimeError(
                "The DAZ CMS data directory in postmaster.opts does not match the discovered cluster folder. "
                "For safety, automatic startup was cancelled."
            )

        creationflags = 0
        if os.name == "nt":
            # PostgreSQL is a console executable. DETACHED_PROCESS can still result
            # in visible console windows on some Windows launch paths; CREATE_NO_WINDOW
            # suppresses those windows while stdout/stderr are captured in the debug log.
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        command = [str(executable), "-D", str(data_dir)]
        try:
            subprocess.Popen(
                command,
                cwd=str(executable.parent),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                creationflags=creationflags,
            )
            self._cms_started_by_this_app = True
            self._cms_started_executable = executable
            self._cms_started_data_dir = data_dir
        except Exception as exc:
            raise RuntimeError(f"Could not start the DAZ CMS PostgreSQL process: {exc}") from exc

    def open_readonly_cms(self):
        try:
            import psycopg2
        except ImportError as exc:
            raise RuntimeError("PostgreSQL support is not installed. Install psycopg2-binary to use DAZ CMS import.") from exc

        try:
            conn = self._connect_readonly_cms_once(psycopg2)
            return conn
        except Exception as initial_error:
            # Only attempt startup after a failed connection. Never launch a second
            # server if the PID file indicates that the cluster may already be running.
            try:
                self._start_daz_cms_if_stopped()
            except Exception as start_error:
                raise RuntimeError(
                    "Could not connect to DAZ CMS, and automatic startup was not possible. "
                    f"Connection error: {initial_error}\nStartup check: {start_error}"
                ) from initial_error

        # PostgreSQL can take a few seconds to initialise its existing cluster.
        deadline = time.monotonic() + 25.0
        last_error = None
        attempt = 0
        while time.monotonic() < deadline:
            attempt += 1
            try:
                conn = self._connect_readonly_cms_once(psycopg2)
                return conn
            except Exception as exc:
                last_error = exc
                time.sleep(0.5)

        raise RuntimeError(
            "The DAZ CMS server did not accept a database connection within 25 seconds. "
            f"Last connection error: {last_error}."
        )

    @staticmethod
    def _normalise_product_name(value):
        """Normalise product names for case-insensitive, whitespace-tolerant matching."""
        return " ".join(str(value or "").split()).casefold()

    def _catalogue_mode(self):
        """Return the selected catalogue mode, tolerating unreliable Qt item data."""
        combo = getattr(self.ui, "catalogueModeCombo", None)
        if combo is not None:
            selected = str(combo.currentData() or "")
            if selected in ("cms_only", "installer_only"):
                return selected
            label = combo.currentText().strip().casefold()
            if label == "cms only":
                return "cms_only"
            if label == "installer files only":
                return "installer_only"
        return "installer_only" if str(self.settings.get("catalogue_mode", "cms_only")) == "installer_only" else "cms_only"

    def preload_cms_installation_cache(self):
        """Queue a non-blocking read of the installed product-name list."""
        if self._catalogue_mode() == "installer_only":
            self._installed_cms_names = None
            return
        if self._cms_installation_cache_loading:
            return
        self._cms_installation_cache_loading = True
        try:
            schema = self.cmsSchemaEdit.text().strip() or "dzcontent"
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", schema):
                raise RuntimeError("CMS schema must contain only letters, numbers and underscores.")
            worker = CMSInstallationCacheWorker(
                self.cms_connection_values(), schema, self._start_daz_cms_if_stopped
            )
            self._cms_installation_cache_worker = worker
            worker.signals.finished.connect(self._cms_installation_cache_finished)
            QThreadPool.globalInstance().start(worker)
        except Exception as exc:
            self._cms_installation_cache_loading = False
            self._cms_installation_cache_worker = None
            self.ui.statusLabel.setText(f"DAZ CMS installation-status preload skipped: {exc}")

    @Slot(object, str)
    def _cms_installation_cache_finished(self, names, error):
        self._cms_installation_cache_loading = False
        self._cms_installation_cache_worker = None
        if names is not None:
            self._installed_cms_names = set(names)
            self._dim_manifest_number_cache = None
            self.ui.statusLabel.setText(
                f"DAZ CMS installation status ready ({len(self._installed_cms_names):,} product names cached)."
            )
            for dialog in list(self._product_details_dialogs):
                try:
                    dialog.update_installation_status()
                except RuntimeError:
                    pass
            self.refresh_all()
        else:
            # Do not cache failures: a later explicit refresh or status request can retry.
            self._installed_cms_names = None
            self.ui.statusLabel.setText(f"DAZ CMS installation-status preload failed: {error}")

    @staticmethod
    def _installation_status_key(product):
        """Stable identity for manual status, independent of catalogue row IDs."""
        guid = str(product["cms_guid"] or "").strip() if "cms_guid" in product.keys() else ""
        store = str(product["store"] or "").strip().casefold()
        token = str(product["store_product_id"] or "").strip().casefold()
        name = MainWindow._normalise_product_name(product["name"] if "name" in product.keys() else "")
        identity = ("cms:" + guid.casefold()) if guid else "|".join((store, token, name))
        return hashlib.sha256(identity.encode("utf-8")).hexdigest()

    def get_manual_installation_status(self, product):
        cache = getattr(self, "_manual_installation_status_cache", None)
        if cache is None:
            cache = {
                str(row["product_key"]): int(row["status"])
                for row in self.db.rows("SELECT product_key, status FROM user_installation_status")
            }
            self._manual_installation_status_cache = cache
        return cache.get(self._installation_status_key(product))

    def set_manual_installation_status(self, product, status):
        key = self._installation_status_key(product)
        if status is None:
            self.db.execute("DELETE FROM user_installation_status WHERE product_key=?", (key,))
            cache = getattr(self, "_manual_installation_status_cache", None)
            if cache is not None:
                cache.pop(key, None)
            return
        self.db.execute("DELETE FROM user_installation_status WHERE product_key=?", (key,))
        self.db.execute(
            "INSERT INTO user_installation_status (product_key, status) VALUES (?, ?)",
            (key, int(status)),
        )
        cache = getattr(self, "_manual_installation_status_cache", None)
        if cache is not None:
            cache[key] = int(status)

    def installation_status_for_product(self, product):
        """Apply the selected mode's CMS/manual installation-status rules."""
        mode = self._catalogue_mode()
        if mode == "installer_only":
            manual = self.get_manual_installation_status(product)
            return "✓ Installed" if manual == 1 else "✗ Not Installed" if manual == 0 else "✗ Not marked installed"
        status = self.cms_installation_status(str(product["name"] or ""))
        if status == "✓ Installed" and not self._has_dim_manifest(product):
            return "✗ Not installed — DIM manifest missing"
        return status

    def cms_installation_status(self, product_name):
        """Return installation status using DAZ CMS tblProduct.fldProductName.

        The list is cached for fast product-page lookups, until the user clicks
        Refresh Install Status. A failed CMS connection is not cached, so the
        next request can retry. Individual content files are not inspected.
        """
        if self._catalogue_mode() == "installer_only":
            return "Unavailable in Installer-only mode"
        if self._installed_cms_names is None:
            if self._cms_installation_cache_loading:
                return "… Checking DAZ CMS"
            conn = None
            try:
                conn = self.open_readonly_cms()
                configured_schema = self.cmsSchemaEdit.text().strip() or "dzcontent"
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", configured_schema):
                    raise RuntimeError("CMS schema must contain only letters, numbers and underscores.")

                with conn.cursor() as cur:
                    # Locate the exact legacy product-name field. Prefer the configured
                    # schema, but support installations where the legacy tables are in
                    # public or another schema.
                    cur.execute(
                        "SELECT table_schema FROM information_schema.columns "
                        "WHERE lower(table_name)=lower(%s) AND lower(column_name)=lower(%s) "
                        "ORDER BY CASE WHEN table_schema=%s THEN 0 "
                        "WHEN table_schema='public' THEN 1 ELSE 2 END, table_schema",
                        ("tblProduct", "fldProductName", configured_schema),
                    )
                    schema_rows = cur.fetchall()
                    if not schema_rows:
                        raise RuntimeError(
                            "Could not find tblProduct.fldProductName in the DAZ CMS database."
                        )
                    product_schema = str(schema_rows[0][0])
                    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", product_schema):
                        raise RuntimeError("The CMS product table schema name is invalid.")
                    cur.execute(
                        f'SELECT "fldProductName" FROM "{product_schema}"."tblProduct" '
                        'WHERE "fldProductName" IS NOT NULL'
                    )
                    self._installed_cms_names = {
                        self._normalise_product_name(row[0])
                        for row in cur.fetchall()
                        if self._normalise_product_name(row[0])
                    }
                if not self._installed_cms_names:
                    self._installed_cms_names = set()
            except Exception as exc:
                return f"? Unknown (CMS unavailable: {exc})"
            finally:
                if conn is not None:
                    try:
                        conn.rollback()
                        conn.close()
                    except Exception:
                        pass

        key = self._normalise_product_name(product_name)
        if key and key in self._installed_cms_names:
            return "✓ Installed"
        return "✗ Not in DAZ CMS"

    def get_cms_content_roots(self, conn, schema):
        """Read the authoritative DAZ CMS content roots from tblBasePath.

        Both Full Import and Update Catalogue call this shared method, so they
        always use the same CMS-registered root list. Do not silently fall back
        to similarly named tables: they may contain a different or incomplete
        set of paths. All queries are read-only SELECTs.
        """
        table_name = "tblBasePath"
        path_col = "fldBasePath"
        with conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM information_schema.tables "
                "WHERE table_schema=%s AND table_name=%s AND table_type='BASE TABLE'",
                (schema, table_name),
            )
            if cur.fetchone() is None:
                raise RuntimeError(
                    f"DAZ CMS schema '{schema}' does not contain the expected "
                    f"table '{table_name}'. Cannot safely determine content roots."
                )

            cur.execute(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_schema=%s AND table_name=%s AND column_name=%s",
                (schema, table_name, path_col),
            )
            if cur.fetchone() is None:
                raise RuntimeError(
                    f"DAZ CMS table '{schema}.{table_name}' does not contain the "
                    f"expected path column '{path_col}'. Cannot safely determine content roots."
                )

            cur.execute(f'SELECT "{path_col}" FROM "{schema}"."{table_name}" ORDER BY 1')
            roots = []
            seen = set()
            for row in cur.fetchall():
                value = str(row[0] or "").strip()
                if not value:
                    continue
                # Deduplicate without changing the original path shown to the user.
                key = value.rstrip("\\\\/")
                if key.casefold() not in seen:
                    roots.append(value)
                    seen.add(key.casefold())

        if not roots:
            raise RuntimeError(
                f"DAZ CMS table '{schema}.{table_name}' contains no content roots."
            )

        # Persist the last successfully read roots for thumbnail workers, which must
        # not open their own CMS database connections. This is local app configuration;
        # the DAZ CMS itself remains read-only.
        try:
            self.settings["cms_content_roots"] = roots
            SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
            SETTINGS_FILE.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
            configured_cms_content_roots.cache_clear()
        except (OSError, TypeError, ValueError):
            # A settings-write failure must not interrupt CMS import or connection tests.
            pass

        return [Path(root).expanduser() for root in roots]

    def get_cms_product_base_categories(self, conn, schema):
        """Map products to DAZ base directories through CMS content-folder relationships."""
        with conn.cursor() as cur:
            cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema=%s AND table_type='BASE TABLE'", (schema,))
            tables = {row[0] for row in cur.fetchall()}
            required = ("tblProduct", "tblProductContent", "tblContent", "tblContentInstance", "tblContentFolders", "tblBasePath")
            if not all(name in tables for name in required):
                return {}, "Legacy CMS content relationships are unavailable"
            expected = {
                "tblProduct": {"RecID", "fldProductName", "fldToken"},
                "tblProductContent": {"fldProduct", "fldContent"},
                "tblContent": {"RecID"},
                "tblContentInstance": {"fldContent", "fldContentFolder"},
                "tblContentFolders": {"RecID", "fldBasePathID", "fldContentFolderParent"},
                "tblBasePath": {"RecID", "fldBasePath"},
            }
            for table, required_cols in expected.items():
                cur.execute("SELECT column_name FROM information_schema.columns WHERE table_schema=%s AND table_name=%s", (schema, table))
                if not required_cols.issubset({row[0] for row in cur.fetchall()}):
                    return {}, f"Required columns are missing from {table}"
            sql = f"""WITH RECURSIVE folder_map(folder_id, base_path_id, depth) AS (
                SELECT f."RecID", f."fldBasePathID", 0
                FROM "{schema}"."tblContentFolders" f
                WHERE f."fldBasePathID" IS NOT NULL
                UNION ALL
                SELECT child."RecID", parent.base_path_id, parent.depth + 1
                FROM "{schema}"."tblContentFolders" child
                JOIN folder_map parent ON child."fldContentFolderParent" = parent.folder_id
                WHERE child."fldBasePathID" IS NULL AND parent.depth < 100
            )
            SELECT p."fldProductName", p."fldToken", bp."fldBasePath", COUNT(*)
            FROM "{schema}"."tblProduct" p
            JOIN "{schema}"."tblProductContent" pc ON pc."fldProduct" = p."RecID"
            JOIN "{schema}"."tblContent" c ON c."RecID" = pc."fldContent"
            JOIN "{schema}"."tblContentInstance" ci ON ci."fldContent" = c."RecID"
            JOIN folder_map fm ON fm.folder_id = ci."fldContentFolder"
            JOIN "{schema}"."tblBasePath" bp ON bp."RecID" = fm.base_path_id
            WHERE bp."fldBasePath" IS NOT NULL AND bp."fldBasePath" <> ''
            GROUP BY p."fldProductName", p."fldToken", bp."fldBasePath"
            ORDER BY p."fldProductName", COUNT(*) DESC"""
            cur.execute(sql)
            rows = cur.fetchall()
        grouped = {}
        for product_name, token, base_path, count in rows:
            root = str(base_path or "").strip().rstrip("\\/")
            category = Path(root.replace("\\", "/")).name if root else ""
            if not category:
                continue
            key = (str(token or "").strip(), str(product_name or "").casefold().strip())
            grouped.setdefault(key, []).append((category, int(count or 0)))
        result = {}
        for key, choices in grouped.items():
            totals = {}
            for category, count in choices:
                totals[category] = totals.get(category, 0) + count
            ordered = sorted(totals.items(), key=lambda item: (-item[1], item[0].casefold()))
            result[key] = {"primary": ordered[0][0], "all": [name for name, _ in ordered]}
        return result, ""



    def test_cms_connection(self):
        self.save_cms_settings()
        conn = None
        try:
            conn = self.open_readonly_cms()
            schema = self.cmsSchemaEdit.text().strip() or "dzcontent"
            # Schema is used only after validating its identifier characters.
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", schema):
                raise RuntimeError("Schema must contain only letters, numbers and underscores.")
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=%s AND table_name='product'", (schema,))
                columns = cur.fetchone()[0]
                if not columns:
                    raise RuntimeError(f"No table named {schema}.product was found.")
                cur.execute(f'SELECT COUNT(*) FROM "{schema}"."product"')
                total = cur.fetchone()[0]
                cur.execute(f'SELECT COUNT(*) FROM "{schema}"."product" WHERE thumbnail_path IS NOT NULL AND thumbnail_path <> %s', ("",))
                with_thumb = cur.fetchone()[0]
            roots = self.get_cms_content_roots(conn, schema)
            self.cmsSummary.setText(
                f"Read-only connection successful. {schema}.product contains {total:,} records; "
                f"{with_thumb:,} have thumbnail paths. Found {len(roots)} content root(s) in DAZ CMS."
            )
            QMessageBox.information(self.ui, "DAZ CMS connection", self.cmsSummary.text())
        except Exception as exc:
            self.cmsSummary.setText(f"Connection failed: {exc}")
            QMessageBox.critical(self.ui, "DAZ CMS connection failed", str(exc))
        finally:
            if conn is not None:
                try: conn.rollback(); conn.close()
                except Exception: pass


    @Slot(object, str)
    def _on_support_metadata_scan_finished(self, data, error):
        """Receive support-file scan results on the GUI thread."""
        result = getattr(self, "_support_scan_wait_result", None)
        event_loop = getattr(self, "_support_scan_wait_loop", None)
        if result is not None:
            result["data"] = data
            result["error"] = error
        if event_loop is not None:
            event_loop.quit()

    @Slot(object, str)
    def _on_cms_metadata_scan_finished(self, data, error):
        """Receive worker results on the GUI thread and resume the waiting import."""
        result = getattr(self, "_cms_metadata_wait_result", None)
        event_loop = getattr(self, "_cms_metadata_wait_loop", None)
        if result is not None:
            result["data"] = data
            result["error"] = error
        if event_loop is not None:
            event_loop.quit()

    def import_cms_products(self, update_only=False):
        if self._catalogue_mode() == "installer_only":
            QMessageBox.information(
                self.ui, "DAZ CMS Disabled",
                "This catalogue is set to Installer Files Only. DAZ CMS import is disabled in this mode. "
                "Change Catalogue data sources in Settings to use DAZ CMS metadata."
            )
            return

        """Import all CMS products, or cheaply identify and process only new products."""
        self.save_cms_settings()
        conn = None
        try:
            schema = self.cmsSchemaEdit.text().strip() or "dzcontent"
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", schema):
                raise RuntimeError("Schema must contain only letters, numbers and underscores.")
            conn = self.open_readonly_cms()
            with conn.cursor() as cur:
                # Introspect columns before selecting so errors are clear if a DAZ version differs.
                cur.execute("SELECT column_name FROM information_schema.columns WHERE table_schema=%s AND table_name='product'", (schema,))
                available = {r[0] for r in cur.fetchall()}
                required = {"name", "store_id", "token", "artists", "description", "guid", "thumbnail_path"}
                missing = sorted(required - available)
                if missing:
                    raise RuntimeError("The CMS product table is missing expected columns: " + ", ".join(missing))
                cur.execute(f"SELECT id, name, store_id, token, artists, description, guid, thumbnail_path FROM \"{schema}\".\"product\" ORDER BY name")
                cms_rows = cur.fetchall()
                # DAZ CMS reserves product ID -10 for the synthetic LOCAL USER entry.
                # Do not import it as a normal catalogue product.
                cms_rows = [
                    row for row in cms_rows
                    if str(row[0]).strip() != "-10"
                    and not (
                        str(row[1] or "").strip().casefold() == "local user"
                        and str(row[2] or "").strip() == "-10"
                    )
                ]
                # Keep every CMS product record in the catalogue. Installation status is
                # determined separately when deciding which page displays each product.

                # Best-effort mapping of numeric store IDs to names, using only verified table/column names.
                store_map = {}
                cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema=%s AND table_type='BASE TABLE'", (schema,))
                table_names = {r[0] for r in cur.fetchall()}
                for table_name in ("store", "stores", "site", "sites", "tblStore"):
                    if table_name not in table_names:
                        continue
                    cur.execute("SELECT column_name FROM information_schema.columns WHERE table_schema=%s AND table_name=%s", (schema, table_name))
                    cols = {r[0] for r in cur.fetchall()}
                    id_col = next((c for c in ("id", "store_id", "site_id", "recid", "RecID", "fldStoreID") if c in cols), None)
                    name_col = next((c for c in ("name", "store_name", "site_name", "title", "fldStoreName", "fldName", "fldStore") if c in cols), None)
                    if id_col and name_col:
                        cur.execute(f'SELECT "{id_col}", "{name_col}" FROM "{schema}"."{table_name}"')
                        store_map = {str(r[0]): str(r[1]) for r in cur.fetchall() if r[0] is not None and r[1]}
                        if store_map:
                            break
            cms_total_rows = len(cms_rows)
            # One-time migration: clear the CMS-generated tags from existing CMS-linked
            # products. The marker is stored in settings so later updates preserve tags
            # that the user adds manually. New CMS imports always start with blank tags.
            if not self.settings.get("cms_personal_tags_reset_v1", False):
                self.db.execute("UPDATE products SET tags='' WHERE cms_guid IS NOT NULL AND cms_guid<>''")
                self.settings["cms_personal_tags_reset_v1"] = True
                SETTINGS_FILE.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
            if update_only:
                # Skip products already present and fully identified, but allow records
                # with missing store/prefix metadata through so Update Catalogue can
                # backfill them from the configured Stores list and Runtime/Support.
                local_rows = self.db.rows(
                    "SELECT name, store_product_id, cms_guid, store, store_prefix FROM products"
                )
                local_by_guid = {
                    str(row["cms_guid"] or "").strip(): row
                    for row in local_rows if str(row["cms_guid"] or "").strip()
                }
                local_by_token_name = {
                    (str(row["name"] or "").casefold().strip(),
                     str(row["store_product_id"] or "").strip()): row
                    for row in local_rows if str(row["store_product_id"] or "").strip()
                }
                rows_to_process = []
                for cms_row in cms_rows:
                    cms_name = str(cms_row[1] or "").casefold().strip()
                    cms_token = str(cms_row[3] or "").strip()
                    cms_guid = str(cms_row[6] or "").strip()
                    existing_row = local_by_guid.get(cms_guid) if cms_guid else None
                    if existing_row is None and cms_token:
                        existing_row = local_by_token_name.get((cms_name, cms_token))
                    if existing_row is None:
                        rows_to_process.append(cms_row)
                        continue
                    needs_store = not str(existing_row["store"] or "").strip()
                    needs_prefix = not str(existing_row["store_prefix"] or "").strip()
                    if needs_store or needs_prefix:
                        rows_to_process.append(cms_row)
                cms_rows = rows_to_process
            self.cmsSummary.setText("Reading DAZ CMS content roots and product categories…")
            QApplication.processEvents()
            roots = self.get_cms_content_roots(conn, schema)
            # Prefer actual CMS content-folder relationships for the main category.
            base_categories, base_category_note = self.get_cms_product_base_categories(conn, schema)

            # Keep the original DAZ category paths, technical content types and keywords
            # in the application's separate metadata DB. This is read-only against CMS;
            # user tags are held in their own table and are never replaced by a refresh.
            metadata_note = ""
            metadata_count = 0
            cms_metadata_by_token = {}
            cms_main_type_by_token = {}
            cms_main_type_by_name = {}
            metadata_db_path = (
                Path(self.settings.get("sqlite_path") or DEFAULT_DB).expanduser().parent
                if self.settings.get("backend", "SQLite") == "SQLite"
                else APP_DIR
            ) / "metadata.sqlite3"
            try:
                from metadata import MetadataStore, read_product_metadata

                metadata_store = MetadataStore(metadata_db_path)
                try:
                    # Run the potentially lengthy category/type/keyword scan on a worker
                    # connection. A nested Qt event loop keeps the window responsive while
                    # the import waits for the metadata result; the worker never touches UI
                    # widgets or shares the main import connection.
                    metadata_loop = QEventLoop()
                    metadata_result = {"data": None, "error": ""}
                    metadata_worker = CMSMetadataReadWorker(self.cms_connection_values(), schema)
                    # Keep the worker alive until its queued completion signal is handled.
                    self._active_cms_metadata_worker = metadata_worker
                    self._cms_metadata_wait_loop = metadata_loop
                    self._cms_metadata_wait_result = metadata_result
                    metadata_worker.signals.finished.connect(
                        self._on_cms_metadata_scan_finished,
                        Qt.ConnectionType.DirectConnection,
                    )
                    QThreadPool.globalInstance().start(metadata_worker)
                    self.cmsSummary.setText(
                        "Scanning DAZ CMS categories and content types in background…"
                    )
                    metadata_loop.exec()
                    self._active_cms_metadata_worker = None
                    self._cms_metadata_wait_loop = None
                    self._cms_metadata_wait_result = None
                    if metadata_result["error"]:
                        raise RuntimeError(metadata_result["error"])
                    cms_metadata_by_token = metadata_result["data"] or {}
                    metadata_records = {
                        MetadataStore.daz_product_key(cms_token): {
                            **source_metadata,
                            "cms_token": cms_token,
                        }
                        for cms_token, source_metadata in cms_metadata_by_token.items()
                    }
                    self.cmsSummary.setText("Saving DAZ CMS metadata to the local metadata database…")
                    QApplication.processEvents()
                    metadata_store.replace_many_cms_metadata(metadata_records, include_keywords=False)
                    metadata_count = len(cms_metadata_by_token)
                finally:
                    metadata_store.close()
                # The user's approved category hierarchy is authoritative for product Type.
                for cms_token, source_metadata in cms_metadata_by_token.items():
                    main_type = self._primary_allowed_category(
                        metadata_store._filter_category_paths(source_metadata.get("category_paths", []))
                    )
                    if main_type:
                        cms_main_type_by_token[str(cms_token)] = main_type
                        names = source_metadata.get("product_names", [])
                        if not names and source_metadata.get("product_name"):
                            names = [source_metadata.get("product_name")]
                        for product_name in names:
                            normalized_name = " ".join(str(product_name or "").split()).casefold()
                            if normalized_name:
                                cms_main_type_by_name[normalized_name] = main_type

            except Exception as metadata_exc:
                # Clear any failed PostgreSQL statement so the existing catalogue
                # import can continue. The connection remains configured read-only.
                try:
                    conn.rollback()
                except Exception:
                    pass
                # A schema/version mismatch must not prevent the existing catalogue
                # import from completing. Report the metadata problem clearly instead.
                cms_metadata_by_token = {}
                cms_main_type_by_token = {}
                cms_main_type_by_name = {}
                metadata_note = str(metadata_exc)

            # CMS keywords belong in metadata.sqlite3, not in the personal Tags field.
            cms_tags_by_product = {}
            # Match CMS store names to the user's configured store/prefix list.
            configured_stores = self.db.rows("SELECT name,prefix FROM stores WHERE prefix<>''")
            def normalise_store_name(value):
                return normalise_store_text(value)
            configured_store_map = {normalise_store_name(row["name"]): row for row in configured_stores}
            # Support metadata may still help infer product/store metadata, but Support
            # artwork is deliberately never assigned as a catalogue thumbnail.
            support_loop = QEventLoop()
            support_result = {"data": None, "error": ""}
            support_worker = SupportMetadataScanWorker(roots)
            self._active_support_scan_worker = support_worker
            self._support_scan_wait_loop = support_loop
            self._support_scan_wait_result = support_result
            support_worker.signals.finished.connect(
                self._on_support_metadata_scan_finished,
                Qt.ConnectionType.DirectConnection,
            )
            self.cmsSummary.setText("Scanning Runtime/Support metadata in background…")
            QThreadPool.globalInstance().start(support_worker)
            support_loop.exec()
            self._active_support_scan_worker = None
            self._support_scan_wait_loop = None
            self._support_scan_wait_result = None
            if support_result["error"]:
                raise RuntimeError("Support metadata scan failed: " + support_result["error"])
            support_lookup = support_result["data"] or {}
            imported = skipped = 0
            stores_assigned = prefixes_assigned = 0
            categories_inferred = 0
            multi_root_products = 0
            report = []
            # Clear legacy CMS Support artwork paths from existing records, while
            # preserving installer/custom artwork stored outside Runtime/Support.
            for image_row in self.db.rows("SELECT id, thumbnail_path, detail_image_path FROM products"):
                image_updates = {}
                for column in ("thumbnail_path", "detail_image_path"):
                    value = str(image_row[column] or "").strip()
                    normalized = value.replace("\\", "/").casefold()
                    path_segments = normalized.strip("/")
                    if "/runtime/support/" in f"/{path_segments}/" or path_segments.startswith("runtime/support/"):
                        image_updates[column] = ""
                if image_updates:
                    assignments = ", ".join(f"{column}=?" for column in image_updates)
                    self.db.execute(
                        f"UPDATE products SET {assignments} WHERE id=?",
                        tuple(image_updates.values()) + (image_row["id"],)
                    )
            self.cmsReport.setSortingEnabled(False)
            self.cmsReport.setRowCount(0)
            for cms_index, (cms_product_id, name, store_id, token, artists, description, guid, thumb_path) in enumerate(cms_rows, 1):
                if cms_index == 1 or cms_index % 25 == 0:
                    self.cmsSummary.setText(f"Importing CMS products: {cms_index:,} of {len(cms_rows):,}…")
                    QApplication.processEvents()
                name = str(name or "").strip()
                if not name:
                    skipped += 1
                    continue
                # Do not assign DAZ Runtime/Support thumbnails. Scan Installers is
                # the sole automatic source of product artwork; unmatched products stay blank.
                resolved_thumb = ""
                status = "Awaiting installer image match"
                # The user's approved root-category list is the only automatic Type source.
                # No match means leave Type blank rather than falling back to an unapproved label.
                cms_token_text = str(token or "").strip()
                category = (
                    cms_main_type_by_token.get(cms_token_text, "")
                    or cms_main_type_by_name.get(" ".join(name.split()).casefold(), "")
                )
                cms_tags = cms_tags_by_product.get(str(cms_product_id), "")
                # Prefer the configured store spelling and prefix when the CMS store name
                # matches one of the user's entries (case/punctuation insensitive).
                cms_store_name = store_map.get(str(store_id), str(store_id if store_id is not None else ""))
                # Match CMS store names only when the normalized names are identical.
                # Fuzzy matching is unsafe here: two unrelated stores can be assigned to
                # each other simply because their metadata happens to score similarly.
                configured_store = configured_store_map.get(normalise_store_name(cms_store_name))
                store_name = configured_store["name"] if configured_store else cms_store_name
                store_prefix = str(configured_store["prefix"] or "") if configured_store else ""

                # Runtime/Support filenames often identify the store explicitly, e.g.
                # DAZ_3D_74271 or Renderosity_89848. Prefer these exact filename clues
                # over CMS store IDs, which vary between DAZ CMS versions. Do not use
                # the XML Vendor field as a store name: it often identifies the creator.
                support_matches = support_lookup.get(name.casefold().strip(), [])
                token_text = str(token or "").strip().casefold()
                if token_text:
                    all_support = [entry for entries in support_lookup.values() for entry in entries]
                    token_matches = [entry for entry in all_support if
                        str(entry.get("product_token", "")).strip().casefold() == token_text or
                        re.search(r"(?:^|_)" + re.escape(token_text) + r"$", str(entry.get("support_stem", "")).casefold())]
                    if token_matches:
                        support_matches = token_matches

                exact_support_stores = {}
                for support_match in support_matches:
                    stem = str(support_match.get("support_stem", "")).strip()
                    token_value = str(support_match.get("product_token", "") or token or "").strip()
                    stem_without_token = stem
                    if token_value and stem_without_token.casefold().endswith(token_value.casefold()):
                        stem_without_token = stem_without_token[: -len(token_value)].rstrip(" _-.")
                    candidates = (
                        support_match.get("store_id", ""),
                        stem_without_token,
                        stem,
                    )
                    for configured in configured_stores:
                        target = normalise_store_name(configured["name"])
                        if not target:
                            continue
                        for candidate in candidates:
                            candidate_norm = normalise_store_name(candidate)
                            if not candidate_norm:
                                continue
                            # Exact normalized store name, or store name followed only
                            # by a numeric product ID in the support filename.
                            if candidate_norm == target:
                                exact_support_stores[configured["name"]] = configured
                                break
                            if candidate_norm.startswith(target):
                                suffix = candidate_norm[len(target):]
                                if suffix.isdigit():
                                    exact_support_stores[configured["name"]] = configured
                                    break

                # A single explicit support-file match is authoritative. If support
                # metadata disagrees or points to multiple stores, do not guess; retain
                # only an exact CMS store-name match when one exists.
                if len(exact_support_stores) == 1:
                    matched_store = next(iter(exact_support_stores.values()))
                    configured_store = matched_store
                    store_name = matched_store["name"]
                    store_prefix = str(matched_store["prefix"] or "")
                elif len(exact_support_stores) > 1:
                    if not configured_store:
                        store_name = ""
                    store_prefix = ""
                existing = self.db.rows("SELECT id FROM products WHERE cms_guid=? AND cms_guid IS NOT NULL AND cms_guid<>'' LIMIT 1", (str(guid or ""),)) if guid else []
                if not existing and token:
                    existing = self.db.rows("SELECT id FROM products WHERE lower(name)=lower(?) AND store_product_id=? LIMIT 1", (name, str(token)))
                if existing:
                    skipped += 1
                    existing_id = int(existing[0]["id"])
                    # Refresh the CMS identity even when the product was originally
                    # matched by name/token and had no GUID stored in the catalogue.
                    self.db.execute(
                        "UPDATE products SET cms_guid=?, cms_store_id=? WHERE id=?",
                        (str(guid or ""), str(store_id or ""), existing_id),
                    )
                    # Installer-folder Type is authoritative whenever a matched archive exists.
                    installer_type = self._installer_type_for_product(existing[0]["id"])
                    if installer_type:
                        category, subtype = installer_type
                        self.db.execute(
                            "UPDATE products SET category=?, category_subtype=? WHERE id=?",
                            (category, subtype, existing_id)
                        )
                    # CMS may enrich metadata but must not overwrite installer-folder Types.
                    current = self.db.rows("SELECT category,category_subtype,store,store_prefix,tags FROM products WHERE id=?", (existing_id,))
                    if current:
                        updates = {}
                        if category and not installer_type and (
                            (
                                str(token or "").strip() in cms_main_type_by_token
                                or " ".join(name.split()).casefold() in cms_main_type_by_name
                            )
                            or not str(current[0]["category"] or "").strip()
                        ):
                            if str(current[0]["category"] or "").strip() != category:
                                updates["category"] = category
                                categories_inferred += 1
                        if store_name and not str(current[0]["store"] or "").strip():
                            updates["store"] = store_name
                            stores_assigned += 1
                        if store_prefix and not str(current[0]["store_prefix"] or "").strip():
                            updates["store_prefix"] = store_prefix
                            prefixes_assigned += 1
                        if updates:
                            assignments = ", ".join(f"{column}=?" for column in updates)
                            self.db.execute(f"UPDATE products SET {assignments} WHERE id=?", tuple(updates.values()) + (existing_id,))
                else:
                    # Import only into the catalogue DB. No SQL writes are sent to the DAZ CMS.
                    self.db.execute("""INSERT INTO products
                        (name, creator, store, store_product_id, store_prefix, category, category_subtype, tags,
                         thumbnail_path, description, cms_guid, cms_store_id, cms_thumbnail_path, thumbnail_status)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (name, str(artists or ""), store_name, str(token or ""), store_prefix, category, "", "",
                         resolved_thumb, str(description or ""), str(guid or ""), str(store_id or ""),
                         str(thumb_path or ""), status))
                    imported += 1
                    if store_name:
                        stores_assigned += 1
                    if store_prefix:
                        prefixes_assigned += 1
                    if category:
                        categories_inferred += 1
                report.append((name, store_name, str(thumb_path or ""), status))
            for record in report:
                r = self.cmsReport.rowCount(); self.cmsReport.insertRow(r)
                for c, value in enumerate(record): self.cmsReport.setItem(r, c, QTableWidgetItem(value))
            self.cmsReport.resizeRowsToContents()
            self.cmsReport.setSortingEnabled(True)

            # Product records remain in the database; refresh classifies them into the two pages.
            self.refresh_all()
            self.refresh_stores()
            self.cmsSummary.setText(
                f"{'Update complete' if update_only else 'Full import complete'}. CMS products checked: {cms_total_rows:,}; "
                f"products selected for processing: {len(cms_rows):,}; added to catalogue: {imported:,}; "
                f"already present/skipped: {skipped:,}; stores assigned/filled: {stores_assigned:,}; "
                f"prefixes assigned/filled: {prefixes_assigned:,}; categories assigned: {categories_inferred:,}; "
                f"products spanning multiple content roots: {multi_root_products:,}. "
                + f"DAZ CMS connection remained read-only. "
                + "Main Types, subtypes and CMS keywords are restricted to the user's supplied allowlists. "
                + (f"DAZ metadata stored for {metadata_count:,} products in {metadata_db_path}. " if not metadata_note else f"DAZ metadata import warning: {metadata_note}. ")
                + "Runtime/Support artwork is not assigned; run Scan Installers to locate suitable product images."
            )
            QMessageBox.information(self.ui, "CMS catalogue operation complete", self.cmsSummary.text())
        except Exception as exc:
            self.cmsSummary.setText(f"{'Update' if update_only else 'Full import'} failed: {exc}")
            QMessageBox.critical(self.ui, "CMS catalogue operation failed", str(exc))
        finally:
            if conn is not None:
                try: conn.rollback(); conn.close()
                except Exception: pass

    @staticmethod
    def xml_values(root):
        """Return XML values keyed by case-folded tag name, ignoring namespaces."""
        return _xml_values_from_tree(root)

    def add_store_tab(self):
        """Load the Designer-built Stores tab and connect its existing behaviour."""
        # Replace the empty Stores placeholder already defined in MainWindow.ui,
        # preserving its tab position instead of adding a duplicate tab.
        store_index = self.ui.mainTabs.indexOf(self.ui.storeTab)
        if store_index < 0:
            raise RuntimeError("MainWindow.ui is missing the Stores tab placeholder.")
        self.ui.mainTabs.removeTab(store_index)
        self.ui.storeTab.deleteLater()
        self.storeTab = load_ui("StoreTab.ui")
        self.ui.mainTabs.insertTab(store_index, self.storeTab, "Stores")
        self.storeNameEdit = self.storeTab.findChild(QLineEdit, "storeNameEdit")
        self.storePrefixEdit = self.storeTab.findChild(QLineEdit, "storePrefixEdit")
        self.saveStoreButton = self.storeTab.findChild(QPushButton, "saveStoreButton")
        self.deleteStoreButton = self.storeTab.findChild(QPushButton, "deleteStoreButton")
        self.clearStoreButton = self.storeTab.findChild(QPushButton, "clearStoreButton")
        self.storesTable = self.storeTab.findChild(QTableWidget, "storesTable")
        required = (
            self.storeNameEdit, self.storePrefixEdit, self.saveStoreButton,
            self.deleteStoreButton, self.clearStoreButton, self.storesTable,
        )
        if any(widget is None for widget in required):
            raise RuntimeError("StoreTab.ui is missing one or more required widgets.")

        self.storesTable.setSortingEnabled(True)
        self.storesTable.horizontalHeader().setSortIndicatorShown(True)
        self.storesTable.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.storesTable.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        stores_header = self.storesTable.horizontalHeader()
        stores_header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        stores_header.setStretchLastSection(False)
        stores_header.setMinimumSectionSize(55)
        self.storesTable.setColumnHidden(0, True)  # Internal database key, not user-facing.
        self.storesTable.setColumnWidth(1, 260)
        self.storesTable.setColumnWidth(2, 140)
        self.storesTable.setColumnWidth(3, 155)
        self.saveStoreButton.clicked.connect(self.save_store)
        self.storeNameEdit.returnPressed.connect(self.save_store)
        self.storePrefixEdit.returnPressed.connect(self.save_store)
        self.deleteStoreButton.clicked.connect(self.delete_store)
        self.clearStoreButton.clicked.connect(self.clear_store_fields)
        self.storesTable.itemSelectionChanged.connect(self.populate_store_fields)
        self.refresh_stores()

    def refresh_stores(self):
        if not hasattr(self, "storesTable"):
            return
        rows = self.db.rows("SELECT id,name,prefix FROM stores ORDER BY lower(name)")
        store_maps = self._store_lookup_maps(rows)
        products = self.db.rows("SELECT store,store_prefix FROM products")
        product_counts = {}
        for product in products:
            name = self.display_product_store(product, store_maps)
            key = normalise_store_text(name)
            if key:
                product_counts[key] = product_counts.get(key, 0) + 1

        self.storesTable.setSortingEnabled(False)
        self.storesTable.setRowCount(0)
        for record in rows:
            r = self.storesTable.rowCount()
            self.storesTable.insertRow(r)
            count = product_counts.get(normalise_store_text(record["name"]), 0)
            values = (record["id"], record["name"], record["prefix"], count)
            for c, value in enumerate(values):
                item = SortableTableWidgetItem(str(value or ""))
                if c == 0:
                    item.setData(Qt.ItemDataRole.UserRole, int(value or 0))
                elif c == 2 and str(value or "").strip().isdigit():
                    item.setData(Qt.ItemDataRole.UserRole, int(str(value).strip()))
                elif c == 3:
                    item.setData(Qt.ItemDataRole.UserRole, int(value or 0))
                self.storesTable.setItem(r, c, item)
        self.storesTable.setSortingEnabled(True)

    def populate_store_fields(self):
        row = self.storesTable.currentRow()
        if row < 0: return
        self.storeNameEdit.setText(self.storesTable.item(row, 1).text())
        self.storePrefixEdit.setText(self.storesTable.item(row, 2).text())

    def clear_store_fields(self):
        self.storesTable.clearSelection()
        self.storeNameEdit.clear(); self.storePrefixEdit.clear()

    def save_store(self):
        name = self.storeNameEdit.text().strip()
        prefix = self.storePrefixEdit.text().strip()
        if not name or not prefix:
            QMessageBox.warning(self.ui, "Store details", "Enter both a store name and its prefix.")
            return
        row = self.storesTable.currentRow()
        try:
            if row >= 0:
                store_id = int(self.storesTable.item(row, 0).text())
                self.db.execute("UPDATE stores SET name=?,prefix=? WHERE id=?", (name, prefix, store_id))
            else:
                existing = self.db.rows("SELECT id FROM stores WHERE lower(name)=lower(?) OR lower(prefix)=lower(?) LIMIT 1", (name, prefix))
                if existing:
                    self.db.execute("UPDATE stores SET name=?,prefix=? WHERE id=?", (name, prefix, existing[0]["id"]))
                else:
                    self.db.execute("INSERT INTO stores(name,prefix) VALUES (?,?)", (name, prefix))
        except Exception as exc:
            QMessageBox.warning(self.ui, "Could not save store", str(exc)); return
        self._dim_manifest_number_cache = None
        self.refresh_stores(); self.clear_store_fields()
        self.ui.statusLabel.setText(f"Store '{name}' saved.")

    def delete_store(self):
        row = self.storesTable.currentRow()
        if row < 0:
            QMessageBox.information(self.ui, "Select a store", "Select a store row first."); return
        store_id = int(self.storesTable.item(row, 0).text())
        name = self.storesTable.item(row, 1).text()
        if QMessageBox.question(self.ui, "Delete store", f"Delete the store definition '{name}'? Existing product records will not be deleted.") != QMessageBox.StandardButton.Yes: return
        self.db.execute("DELETE FROM stores WHERE id=?", (store_id,))
        self._dim_manifest_number_cache = None
        self.refresh_stores(); self.clear_store_fields()

    def store_match_for_identifier(self, identifier):
        ident = str(identifier or "").strip()
        if not ident:
            return None
        stores = self.db.rows("SELECT name,prefix FROM stores WHERE prefix<>'' ORDER BY length(name) DESC")
        scored = [(store_name_match_score(store["name"], [ident]), store) for store in stores]
        scored = [item for item in scored if item[0] >= 0.82]
        if not scored:
            return None
        scored.sort(key=lambda item: item[0], reverse=True)
        if len(scored) > 1 and scored[0][0] - scored[1][0] < 0.06:
            return None
        store = scored[0][1]
        return {"name": store["name"], "prefix": store["prefix"]}

    def add_installer_tab(self):
        """Load the Designer-built Scan Installers tab and connect its behaviour."""
        # Replace the Designer placeholder instead of appending a duplicate tab.
        placeholder = self.ui.installerMatchingTab
        index = self.ui.mainTabs.indexOf(placeholder)
        if index < 0:
            raise RuntimeError("MainWindow.ui is missing the Scan Installers tab placeholder.")
        self.installerTab = load_ui("InstallerMatchingTab.ui")
        self.ui.mainTabs.removeTab(index)
        self.ui.mainTabs.insertTab(index, self.installerTab, "Scan Installers")
        placeholder.deleteLater()
        self.ui.installerMatchingTab = self.installerTab
        def widget(widget_type, name):
            result = self.installerTab.findChild(widget_type, name)
            if result is None:
                raise RuntimeError(f"Scan Installers UI is missing required widget: {name}")
            return result

        self.installerRootEdit = widget(QLineEdit, "installerRootEdit")
        self.saveInstallerRootButton = widget(QPushButton, "saveInstallerRootButton")
        self.scanInstallersButton = widget(QPushButton, "scanInstallersButton")
        self.updateInstallersButton = widget(QPushButton, "updateInstallersButton")
        self.installerSummary = widget(QLabel, "installerSummary")
        self.installerReport = widget(QTableWidget, "installerReport")
        browse = widget(QPushButton, "browseInstallerRootButton")
        mapping_button = widget(QPushButton, "manageTypeMappingsButton")
        mapping_button.clicked.connect(self.manage_installer_type_mappings)
        copy_selected_button = widget(QPushButton, "copySelectedInstallerRowsButton")
        copy_all_button = widget(QPushButton, "copyAllInstallerRowsButton")

        self.installerRootEdit.setText(str(self.settings.get("installer_root", "")))
        browse.clicked.connect(self.browse_installer_root)
        self.saveInstallerRootButton.clicked.connect(self.save_installer_root)
        self.scanInstallersButton.clicked.connect(lambda: self.scan_installers(update_only=False))
        self.updateInstallersButton.clicked.connect(lambda: self.scan_installers(update_only=True))
        copy_selected_button.clicked.connect(self.copy_installer_report_rows)
        copy_all_button.clicked.connect(self.copy_all_installer_report_rows)

        self.installerReport.setSortingEnabled(True)
        self.installerReport.horizontalHeader().setSortIndicatorShown(True)
        self.installerReport.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.installerReport.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.installerReport.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.installerReport.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.installerReport.customContextMenuRequested.connect(self.copy_installer_report_context_menu)
        # Keep the report's data behaviour in Python; visual layout stays editable in Designer.
        self.installerReport.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.installerReport.verticalHeader().setDefaultSectionSize(36)
        installer_header = self.installerReport.horizontalHeader()
        installer_header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        installer_header.setStretchLastSection(False)
        installer_header.setMinimumSectionSize(55)

    def copy_installer_report_rows(self):
        """Copy selected installer report rows as tab-separated text for troubleshooting."""
        rows = sorted({index.row() for index in self.installerReport.selectionModel().selectedRows()})
        if not rows:
            rows = sorted({index.row() for index in self.installerReport.selectedIndexes()})
        if not rows:
            QMessageBox.information(self.ui, "Copy installer report", "Select one or more report rows first.")
            return
        headers = [
            self.installerReport.horizontalHeaderItem(col).text()
            for col in range(self.installerReport.columnCount())
        ]
        lines = ["\t".join(headers)]
        for row in rows:
            values = []
            for col in range(self.installerReport.columnCount()):
                item = self.installerReport.item(row, col)
                values.append(item.text() if item else "")
            lines.append("\t".join(values))
        QApplication.clipboard().setText("\n".join(lines))
        self.ui.statusLabel.setText(f"Copied {len(rows)} installer report row(s) to the clipboard.")

    def copy_all_installer_report_rows(self):
        """Copy the complete installer report, including its column headings."""
        if self.installerReport.rowCount() == 0:
            QMessageBox.information(self.ui, "Copy installer report", "There are no report rows to copy yet.")
            return
        self.installerReport.selectAll()
        self.copy_installer_report_rows()
        self.installerReport.clearSelection()

    def copy_installer_report_context_menu(self, position):
        menu = QMenu(self.installerReport)
        copy_action = menu.addAction("Copy selected rows")
        copy_all_action = menu.addAction("Copy all report rows")
        chosen = menu.exec(self.installerReport.viewport().mapToGlobal(position))
        if chosen == copy_action:
            self.copy_installer_report_rows()
        elif chosen == copy_all_action:
            self.installerReport.selectAll()
            self.copy_installer_report_rows()
            self.installerReport.clearSelection()

    def browse_installer_root(self):
        path = QFileDialog.getExistingDirectory(self.ui, "Choose installer folder", self.installerRootEdit.text().strip())
        if path:
            self.installerRootEdit.setText(path)

    def manage_installer_type_mappings(self):
        """Edit persistent mappings from installer folder names to catalogue Types."""
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QDialogButtonBox, QHeaderView

        dialog = QDialog(self.ui)
        dialog.setWindowTitle("Installer Folder Type Mappings")
        dialog.resize(760, 420)
        layout = QVBoxLayout(dialog)
        help_label = QLabel(
            "The first folder below the configured installer root determines the Type. "
            "Unmapped folders use their own folder name. Add a mapping to rename a Type "
            "or assign a subtype; DAZ CMS categories never override installer-folder Types."
        )
        help_label.setWordWrap(True)
        layout.addWidget(help_label)
        table = QTableWidget(dialog)
        table.setColumnCount(3)
        table.setHorizontalHeaderLabels(["Installer folder name", "Catalogue Type", "Subtype (optional)"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setRowCount(0)
        mappings = self.settings.get("installer_type_mappings", {})
        if not isinstance(mappings, dict):
            mappings = {}
        for folder, mapping in sorted(mappings.items(), key=lambda item: str(item[0]).casefold()):
            if not isinstance(mapping, dict):
                mapping = {"type": str(mapping or ""), "subtype": ""}
            row = table.rowCount()
            table.insertRow(row)
            for col, value in enumerate((folder, mapping.get("type", ""), mapping.get("subtype", ""))):
                table.setItem(row, col, QTableWidgetItem(str(value or "")))
        layout.addWidget(table)
        actions = QHBoxLayout()
        add_button = QPushButton("Add Mapping", dialog)
        remove_button = QPushButton("Remove Selected", dialog)
        actions.addWidget(add_button)
        actions.addWidget(remove_button)
        actions.addStretch(1)
        layout.addLayout(actions)
        add_button.clicked.connect(lambda: table.insertRow(table.rowCount()))
        remove_button.clicked.connect(lambda: [table.removeRow(index) for index in sorted(
            {item.row() for item in table.selectedItems()}, reverse=True
        )])
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel, dialog
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        updated = {}
        for row in range(table.rowCount()):
            folder = table.item(row, 0).text().strip() if table.item(row, 0) else ""
            mapped_type = table.item(row, 1).text().strip() if table.item(row, 1) else ""
            subtype = table.item(row, 2).text().strip() if table.item(row, 2) else ""
            if folder and mapped_type:
                updated[folder] = {"type": mapped_type, "subtype": subtype}
        self.settings["installer_type_mappings"] = updated
        try:
            SETTINGS_FILE.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
        except Exception as exc:
            QMessageBox.critical(self.ui, "Could not save Type mappings", str(exc))
            return
        changed = self.reapply_installer_types()
        self.refresh_all()
        QMessageBox.information(
            self.ui, "Type mappings saved",
            f"Saved {len(updated):,} folder mapping(s). Updated Types for {changed:,} product(s). "
            "Products without a matched installer archive are unchanged."
        )

    def _installer_types_for_products(self):
        """Resolve folder-derived Types in one archive query, avoiding per-product DB lookups."""
        root_text = str(self.settings.get("installer_root", "") or "").strip()
        if not root_text:
            return {}
        root = Path(root_text).expanduser()
        if not root.is_dir():
            return {}
        mapping_values = self.settings.get("installer_type_mappings", {})
        mappings = {
            str(folder).strip().casefold(): value
            for folder, value in mapping_values.items()
            if str(folder).strip()
        } if isinstance(mapping_values, dict) else {}
        resolved = {}
        for row in self.db.rows("SELECT product_id, path FROM archives ORDER BY product_id, path"):
            product_id = str(row["product_id"])
            if product_id in resolved:
                continue
            try:
                archive = Path(str(row["path"] or "")).expanduser()
                relative = archive.resolve().relative_to(root.resolve())
                folder = relative.parts[0] if len(relative.parts) > 1 else root.name
            except (OSError, ValueError):
                continue
            mapping = mappings.get(folder.casefold())
            if isinstance(mapping, dict):
                mapped_type = str(mapping.get("type") or "").strip()
                subtype = str(mapping.get("subtype") or "").strip()
                if mapped_type:
                    resolved[product_id] = (mapped_type, subtype)
            elif mapping:
                resolved[product_id] = (str(mapping).strip(), "")
            else:
                resolved[product_id] = (folder, "")
        return resolved

    def _installer_type_for_product(self, product_id):
        """Resolve Type from saved installer paths; CMS metadata is deliberately ignored."""
        root_text = str(self.settings.get("installer_root", "") or "").strip()
        if not root_text:
            return None
        root = Path(root_text).expanduser()
        if not root.is_dir():
            return None
        rows = self.db.rows("SELECT path FROM archives WHERE product_id=? ORDER BY path", (product_id,))
        mapping_values = self.settings.get("installer_type_mappings", {})
        mappings = {
            str(folder).strip().casefold(): value
            for folder, value in mapping_values.items()
            if str(folder).strip()
        } if isinstance(mapping_values, dict) else {}
        for row in rows:
            try:
                archive = Path(str(row["path"] or "")).expanduser()
                relative = archive.resolve().relative_to(root.resolve())
                folder = relative.parts[0] if len(relative.parts) > 1 else root.name
            except (OSError, ValueError):
                continue
            mapping = mappings.get(folder.casefold())
            if isinstance(mapping, dict):
                mapped_type = str(mapping.get("type") or "").strip()
                subtype = str(mapping.get("subtype") or "").strip()
                if mapped_type:
                    return mapped_type, subtype
            elif mapping:
                return str(mapping).strip(), ""
            return folder, ""
        return None

    def reapply_installer_types(self):
        """Reapply folder-derived Types to every product with a saved installer match."""
        resolved_products = self._installer_types_for_products()
        if not resolved_products:
            return 0
        products = self.db.rows("SELECT id, category, category_subtype FROM products")
        updates = []
        for product in products:
            resolved = resolved_products.get(str(product["id"]))
            if not resolved:
                continue
            mapped_type, subtype = resolved
            if (str(product["category"] or "") != mapped_type
                    or str(product["category_subtype"] or "") != subtype):
                updates.append((mapped_type, subtype, product["id"]))
        for mapped_type, subtype, product_id in updates:
            self.db.execute(
                "UPDATE products SET category=?, category_subtype=? WHERE id=?",
                (mapped_type, subtype, product_id)
            )
        return len(updates)

    def save_installer_root(self):
        root = self.installerRootEdit.text().strip()
        self.settings["installer_root"] = root
        try:
            SETTINGS_FILE.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
            self.installerSummary.setText("Installer location saved.")
            self.ui.statusLabel.setText("Installer location saved.")
        except Exception as exc:
            QMessageBox.critical(self.ui, "Could not save installer location", str(exc))

    @staticmethod
    def image_pixel_area(candidate):
        """Read image dimensions without fully decoding large artwork files."""
        reader = QImageReader(str(candidate))
        size = reader.size()
        if not size.isValid():
            return 0
        return size.width() * size.height()

    @staticmethod
    def filename_key(value):
        return re.sub(r"[^a-z0-9]+", "", str(value or "").casefold())

    @staticmethod
    def numeric_product_id(value):
        raw = str(value or "").strip()
        digits = re.sub(r"\D", "", raw)
        return str(int(digits)) if digits else ""

    @staticmethod
    def parse_installer_stem(stem):
        # Typical names: PREFIX00007972-01_DIRECTORsCUTTinPanAlley
        match = re.match(r"^([A-Za-z]+)(\d+)-\d+_(.+)$", stem)
        if not match:
            return None
        prefix, product_number, product_name = match.groups()
        return {"prefix": prefix.upper(), "number": str(int(product_number)), "name": product_name}

    @staticmethod
    def read_installer_archive_metadata(archive_path):
        """Read product metadata from a ZIP without extracting its contents."""
        archive_path = Path(archive_path)
        parsed_name = MainWindow.parse_installer_stem(archive_path.stem)
        with zipfile.ZipFile(archive_path, "r") as archive:
            members = [
                name for name in archive.namelist()
                if not name.endswith("/")
            ]
            normalized_members = [
                (name, name.replace("\\", "/").casefold().lstrip("/"))
                for name in members
            ]
            product_files = [
                (name, normalized)
                for name, normalized in normalized_members
                if normalized.endswith("/runtime/support/product.dsx")
                or normalized == "runtime/support/product.dsx"
            ]
            supplement_files = [
                (name, normalized)
                for name, normalized in normalized_members
                if normalized == "supplement.dsx"
                or normalized.endswith("/supplement.dsx")
            ]

            def choose_member(candidates):
                if not candidates:
                    return None
                # Prefer the shortest path (usually the archive's canonical metadata file).
                return sorted(candidates, key=lambda item: (item[1].count("/"), len(item[1]), item[1]))[0][0]

            product_member = choose_member(product_files)
            supplement_member = choose_member(supplement_files)
            product_values = (
                MainWindow.xml_values(ET.fromstring(archive.read(product_member)))
                if product_member else {}
            )
            supplement_values = (
                MainWindow.xml_values(ET.fromstring(archive.read(supplement_member)))
                if supplement_member else {}
            )

        def first(values, *keys):
            for key in keys:
                value = str(values.get(key.casefold(), "") or "").strip()
                if value:
                    return value
            return ""

        name = (
            first(product_values, "productname", "name")
            or first(supplement_values, "productname", "name")
            or (parsed_name["name"] if parsed_name else "")
        )
        token = first(
            product_values, "producttoken", "storeproductid", "storeproducttoken", "token"
        )
        # The filename prefix is store-specific; any parsed installer SKU can
        # supply the numeric product ID when the archive metadata omits it.
        if not token and parsed_name:
            token = parsed_name["number"]
        store = first(product_values, "store", "storename", "vendor")
        creator = first(product_values, "artist", "artists", "creator")
        description = (
            first(product_values, "description", "longdescription")
            or first(supplement_values, "description", "longdescription")
        )
        global_id = first(product_values, "globalid", "globalguid", "guid")

        return {
            "name": name,
            "creator": creator,
            "store": store,
            "store_product_id": token,
            "description": description,
            "installer_global_id": global_id,
            "has_product_metadata": bool(product_member),
            "has_supplement_metadata": bool(supplement_member),
        }

    def _populate_installer_report(self, report):
        """Replace the installer report rows while sorting is temporarily disabled."""
        self.installerReport.setSortingEnabled(False)
        self.installerReport.setRowCount(0)
        for values in report:
            row = self.installerReport.rowCount()
            self.installerReport.insertRow(row)
            for col, value in enumerate(values):
                self.installerReport.setItem(
                    row, col, SortableTableWidgetItem(str(value))
                )
        self.installerReport.setSortingEnabled(True)

    def import_installer_products(self, root=None, update_only=False, show_message=True):
        """Import product records from installer ZIP metadata without connecting to CMS.

        Product.dsx supplies detailed identity fields where available; Supplement.dsx
        is a fallback for the product name. Compatibility ProductTags are deliberately
        not imported as user-facing catalogue tags.
        """
        if self._catalogue_mode() != "installer_only":
            summary = "Select Installer Files as the catalogue source before importing installer archives."
            if show_message:
                QMessageBox.information(self.ui, "Installer Files Import", summary)
            return summary

        if root is not None:
            root_value = root
        elif hasattr(self, "installerRootEdit"):
            root_value = self.installerRootEdit.text().strip()
        else:
            root_value = self.settings.get("installer_root", "")
        root_path = Path(str(root_value or "").strip()).expanduser()
        if not str(root_value or "").strip() or not root_path.is_dir():
            summary = "Choose an existing installer folder before importing installer archives."
            if show_message:
                QMessageBox.warning(self.ui, "Installer Files Import", summary)
            return summary

        self.settings["installer_root"] = str(root_path)
        if root is None and hasattr(self, "installerRootEdit"):
            self.save_installer_root()
        archives = sorted(
            (path for path in root_path.rglob("*") if path.is_file() and path.suffix.casefold() == ".zip"),
            key=lambda path: str(path).casefold()
        )
        products = [
            dict(row) for row in self.db.rows(
                "SELECT id, name, store, store_product_id, store_prefix, creator, category, "
                "category_subtype, description, installer_global_id FROM products "
                "WHERE UPPER(TRIM(name)) <> 'LOCAL USER' ORDER BY name COLLATE NOCASE"
            )
        ]
        stores = self.db.rows("SELECT name, prefix FROM stores")
        store_prefix_by_name = {
            self.filename_key(row["name"]): str(row["prefix"] or "").strip().upper()
            for row in stores if self.filename_key(row["name"])
        }
        imported = updated = skipped = failed = 0
        report = []

        for archive_index, archive_path in enumerate(archives, 1):
            if archive_index == 1 or archive_index % 25 == 0:
                self.installerSummary.setText(
                    f"Reading installer metadata: {archive_index:,} of {len(archives):,}…"
                )
                QApplication.processEvents()
            try:
                metadata = self.read_installer_archive_metadata(archive_path)
            except (OSError, zipfile.BadZipFile, ET.ParseError, RuntimeError, ValueError) as exc:
                failed += 1
                report.append((archive_path.name, f"Unreadable archive metadata: {exc}", str(archive_path), ""))
                continue

            name = str(metadata["name"] or "").strip()
            if not name:
                skipped += 1
                report.append((archive_path.name, "No product name in archive metadata or filename", str(archive_path), ""))
                continue

            token_key = self.numeric_product_id(metadata["store_product_id"])
            store_key = self.filename_key(metadata["store"])
            name_key = self.filename_key(name)
            candidates = []
            for product in products:
                existing_token = self.numeric_product_id(product["store_product_id"])
                existing_store = self.filename_key(product["store"])
                existing_name = self.filename_key(product["name"])
                same_store = not store_key or not existing_store or store_key == existing_store
                if token_key and existing_token == token_key and same_store:
                    candidates.append((2 if existing_name == name_key else 1, product))
                elif existing_name == name_key and same_store and (
                    not token_key or not existing_token
                ):
                    candidates.append((1, product))

            candidates.sort(key=lambda item: item[0], reverse=True)
            if len(candidates) > 1 and candidates[0][0] == candidates[1][0]:
                skipped += 1
                report.append((name, "Ambiguous existing catalogue match", str(archive_path), ""))
                continue

            product = candidates[0][1] if candidates else None
            if product is None and update_only:
                skipped += 1
                report.append((name, "Not imported in update-only mode", str(archive_path), ""))
                continue

            if product is None:
                store_name = str(metadata["store"] or "").strip()
                store_prefix = store_prefix_by_name.get(self.filename_key(store_name), "")
                self.db.execute(
                    "INSERT INTO products "
                    "(name, creator, store, store_product_id, store_prefix, category, category_subtype, "
                    "tags, thumbnail_path, description, cms_guid, cms_store_id, cms_thumbnail_path, "
                    "thumbnail_status, installer_global_id) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        name, str(metadata["creator"] or "").strip(), store_name,
                        str(metadata["store_product_id"] or "").strip(), store_prefix,
                        "", "", "", "", str(metadata["description"] or "").strip(),
                        "", "", "", "Awaiting installer image match",
                        str(metadata["installer_global_id"] or "").strip(),
                    )
                )
                inserted = self.db.rows("SELECT id FROM products ORDER BY id DESC LIMIT 1")
                if not inserted:
                    failed += 1
                    report.append((name, "Insert did not return a product ID", str(archive_path), ""))
                    continue
                product_id = int(inserted[0]["id"])
                imported += 1
                product = {
                    "id": product_id, "name": name, "store": metadata["store"],
                    "store_product_id": metadata["store_product_id"],
                    "store_prefix": store_prefix, "creator": metadata["creator"],
                    "category": "", "category_subtype": "",
                    "description": metadata["description"],
                    "installer_global_id": metadata["installer_global_id"],
                }
                products.append(product)
                status = "Imported from installer metadata"
            else:
                product_id = int(product["id"])
                updates = {}
                fillable = {
                    "creator": str(metadata["creator"] or "").strip(),
                    "store": str(metadata["store"] or "").strip(),
                    "store_product_id": str(metadata["store_product_id"] or "").strip(),
                    "store_prefix": store_prefix_by_name.get(self.filename_key(metadata["store"]), ""),
                    "description": str(metadata["description"] or "").strip(),
                    "installer_global_id": str(metadata["installer_global_id"] or "").strip(),
                }
                for column, value in fillable.items():
                    if value and not str(product[column] or "").strip():
                        updates[column] = value
                if updates:
                    assignments = ", ".join(f"{column}=?" for column in updates)
                    self.db.execute(
                        f"UPDATE products SET {assignments} WHERE id=?",
                        tuple(updates.values()) + (product_id,)
                    )
                    updated += 1
                status = "Existing product matched"

            existing_archive = self.db.rows(
                "SELECT id FROM archives WHERE product_id=? AND path=? LIMIT 1",
                (product_id, str(archive_path))
            )
            if not existing_archive:
                self.db.execute(
                    "INSERT INTO archives(product_id, path) VALUES (?,?)",
                    (product_id, str(archive_path))
                )
            installer_type = self._installer_type_for_product(product_id)
            if installer_type:
                mapped_type, subtype = installer_type
                current_category = str(product["category"] or "").strip()
                current_subtype = str(product["category_subtype"] or "").strip()
                if current_category != mapped_type or current_subtype != subtype:
                    self.db.execute(
                        "UPDATE products SET category=?, category_subtype=? WHERE id=?",
                        (mapped_type, subtype, product_id)
                    )
                    product["category"] = mapped_type
                    product["category_subtype"] = subtype
            report.append((name, status, str(archive_path), str(metadata["installer_global_id"] or "")))

        summary = (
            f"Installer Files import complete. ZIP archives checked: {len(archives):,}; "
            f"new products: {imported:,}; existing products enriched: {updated:,}; "
            f"skipped: {skipped:,}; archive errors: {failed:,}. No CMS connection was used."
        )
        MainWindow._populate_installer_report(self, report)
        self.installerSummary.setText(summary)
        self.refresh_all()
        self.refresh_stores()
        if show_message:
            QMessageBox.information(self.ui, "Installer Files Import", summary)
        return summary

    @staticmethod
    def match_installer_archive_to_product(archive_stem, products):
        """Return a unique existing product match for a DAZ installer filename."""
        parsed = MainWindow.parse_installer_stem(archive_stem)
        if not parsed:
            return None, "Unrecognised filename"

        archive_name_key = MainWindow.filename_key(parsed["name"])
        candidates = []
        for product in products:
            product_number = MainWindow.numeric_product_id(product["store_product_id"])
            product_name_key = MainWindow.filename_key(product["name"])
            number_match = bool(product_number and product_number == parsed["number"])
            name_match = bool(archive_name_key and product_name_key == archive_name_key)
            if not number_match and not name_match:
                continue
            # Product number is the strongest identifier; an exact normalized name
            # breaks ties and also supports products whose store ID is missing.
            score = (100 if number_match else 0) + (50 if name_match else 0)
            candidates.append((score, product))
        if not candidates:
            return None, "No product match"

        candidates.sort(key=lambda item: item[0], reverse=True)
        if len(candidates) > 1 and candidates[0][0] == candidates[1][0]:
            return None, "Ambiguous product match"
        return candidates[0][1], "Matched"

    def scan_installers(self, update_only=False):
        """Match installer ZIPs and same-stem images to existing catalogue products.

        Full Scan rebuilds artwork assignments from the selected installer folder.
        Update Scan only fills missing artwork fields and preserves existing paths.
        This scanner never queries CMS or creates catalogue products.
        """
        root_text = self.installerRootEdit.text().strip()
        root = Path(root_text).expanduser() if root_text else None
        if root is None or not root.is_dir():
            QMessageBox.warning(self.ui, "Installer folder", "Choose an existing installer folder first.")
            return
        self.save_installer_root()

        archive_exts = {".zip"}
        image_exts = {".jpg", ".jpeg", ".png"}
        operation = "Update Scan" if update_only else "Full Scan"
        self.installerSummary.setText(
            f"{operation}: scanning for ZIP archives and matching JPG/JPEG/PNG artwork…"
        )
        QApplication.processEvents()
        try:
            files = []
            for scan_index, file_path in enumerate(root.rglob("*"), 1):
                try:
                    if file_path.is_file():
                        files.append(file_path)
                except OSError:
                    continue
                if scan_index % 500 == 0:
                    self.installerSummary.setText(
                        f"Scanning installer folders… checked {scan_index:,} filesystem entries."
                    )
                    QApplication.processEvents()
        except (OSError, PermissionError) as exc:
            QMessageBox.warning(
                self.ui, "Installer folder", f"Could not scan the selected folder.\n\n{exc}"
            )
            return

        archives = sorted(
            (path for path in files if path.suffix.casefold() in archive_exts),
            key=lambda path: str(path).casefold()
        )
        images_by_stem = {}
        images_by_installer_id = {}
        images_by_name = {}
        for path in files:
            if path.suffix.casefold() not in image_exts:
                continue
            stem_key = self.filename_key(path.stem)
            images_by_stem.setdefault(stem_key, []).append(path)
            images_by_name.setdefault(stem_key, []).append(path)

            parsed_image = MainWindow.parse_installer_stem(path.stem)
            if parsed_image:
                # Artwork filenames can use a different configured store prefix
                # from the ZIP filename. The numeric product number is the shared
                # identifier; prefix differences must not prevent image matching.
                images_by_installer_id.setdefault(parsed_image["number"], []).append(path)
                parsed_name_key = self.filename_key(parsed_image["name"])
                if parsed_name_key:
                    images_by_name.setdefault(parsed_name_key, []).append(path)

        products = self.db.rows(
            "SELECT id, name, store_product_id, thumbnail_path, detail_image_path "
            "FROM products WHERE UPPER(TRIM(name)) <> 'LOCAL USER' ORDER BY name COLLATE NOCASE"
        )
        matched = 0
        missing_image = 0
        unmatched = 0
        ambiguous = 0
        updated = 0
        preserved = 0
        report = []

        for archive_index, archive in enumerate(archives, 1):
            self.installerSummary.setText(
                f"Matching ZIP artwork: {archive_index:,} of {len(archives):,}…"
            )
            QApplication.processEvents()

            product, match_status = self.match_installer_archive_to_product(
                archive.stem, products
            )
            if product is None:
                if match_status == "Ambiguous product match":
                    ambiguous += 1
                else:
                    unmatched += 1
                report.append((archive.stem, match_status, str(archive), ""))
                continue

            # Prefer an exact ZIP/image stem match. Some installer collections name
            # artwork by the installer SKU or product name instead, so use those
            # deterministic fallbacks before declaring the image missing.
            image_candidates = images_by_stem.get(self.filename_key(archive.stem), [])
            parsed_archive = MainWindow.parse_installer_stem(archive.stem)
            if not image_candidates and parsed_archive:
                # Do not require the artwork and archive to share a store prefix.
                image_candidates = images_by_installer_id.get(parsed_archive["number"], [])
                # If the numeric ID occurs under multiple stores, prefer artwork
                # whose normalized product name also matches this archive.
                archive_name_key = self.filename_key(parsed_archive["name"])
                if archive_name_key and image_candidates:
                    same_name = [
                        image for image in image_candidates
                        if (parsed_image := MainWindow.parse_installer_stem(image.stem))
                        and self.filename_key(parsed_image["name"]) == archive_name_key
                    ]
                    if same_name:
                        image_candidates = same_name
            if not image_candidates:
                product_name_key = self.filename_key(product["name"])
                image_candidates = images_by_name.get(product_name_key, []) if product_name_key else []
            if not image_candidates:
                missing_image += 1
                report.append((str(product["name"]), "Matching image not found", str(archive), ""))
                continue

            # Prefer an image beside the ZIP; if several formats exist, choose the
            # largest available image. This is deterministic and case-insensitive.
            same_folder = [
                image for image in image_candidates
                if image.parent == archive.parent
            ]
            choices = same_folder or image_candidates
            image_path = str(sorted(
                choices, key=lambda image: (self.image_pixel_area(image), str(image).casefold()),
                reverse=True
            )[0].resolve())

            current_detail = str(product["detail_image_path"] or "").strip()
            current_thumbnail = str(product["thumbnail_path"] or "").strip()
            if update_only:
                # Update Scan is deliberately non-destructive: populate only blank
                # artwork fields and leave any existing user/catalogue assignments alone.
                updates = {}
                if not current_detail:
                    updates["detail_image_path"] = image_path
                if not current_thumbnail:
                    updates["thumbnail_path"] = image_path
                if updates:
                    assignments = ", ".join(f"{column}=?" for column in updates)
                    self.db.execute(
                        f"UPDATE products SET {assignments} WHERE id=?",
                        tuple(updates.values()) + (product["id"],)
                    )
                    updated += 1
                    status = "Artwork assigned to missing field(s)"
                else:
                    preserved += 1
                    status = "Existing artwork preserved"
            else:
                # Full Scan explicitly rebuilds both artwork paths from the matching
                # installer image, even if a previous assignment exists.
                if current_detail != image_path or current_thumbnail != image_path:
                    self.db.execute(
                        "UPDATE products SET detail_image_path=?, thumbnail_path=? WHERE id=?",
                        (image_path, image_path, product["id"])
                    )
                    updated += 1
                status = "Artwork matched"

            matched += 1
            report.append((str(product["name"]), status, str(archive), image_path))

        MainWindow._populate_installer_report(self, report)

        scan_kind = "Update artwork scan" if update_only else "Full artwork scan"
        self.installerSummary.setText(
            f"{scan_kind} complete: checked {len(files):,} file(s); "
            f"ZIP archives: {len(archives):,}; products matched: {matched:,}; "
            f"products updated: {updated:,}; existing artwork preserved: {preserved:,}; "
            f"matching images missing: {missing_image:,}; unmatched archives: {unmatched:,}; "
            f"ambiguous product matches: {ambiguous:,}. No CMS scan or product creation was performed."
        )
        self.refresh_all()
        QMessageBox.information(self.ui, scan_kind, self.installerSummary.text())

    def setup_product_details_panel(self):
        """Add a compact, resizable quick-summary panel beside the catalogue."""
        self.catalogueSplitter = QSplitter(Qt.Orientation.Horizontal, self.ui.dazCMSTab)
        self.catalogueSplitter.setObjectName("catalogueDetailsSplitter")
        self.catalogueSplitter.setChildrenCollapsible(False)

        old_layout = self.ui.dazCMSTab.layout()
        left = QWidget(self.ui.dazCMSTab)
        left.setObjectName("catalogueBrowserPane")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 8, 0)
        while old_layout.count():
            item = old_layout.takeAt(0)
            if item.widget() is not None:
                widget = item.widget()
                widget.setParent(left)
                left_layout.addWidget(widget)
            elif item.layout() is not None:
                child_layout = item.layout()
                child_layout.setParent(None)
                left_layout.addLayout(child_layout)
            else:
                left_layout.addItem(item)

        self.catalogueSplitter.addWidget(left)
        panel = load_ui("ProductDetailsPanel.ui", self.catalogueSplitter)
        self.productDetailsTitle = panel.findChild(QLabel, "productDetailsTitle")
        self.productDetailsHint = panel.findChild(QLabel, "productDetailsHint")
        self.apply_catalogue_header_styles()
        self.productDetailsScroll = panel.findChild(QScrollArea, "productDetailsScroll")
        self.productDetailsContent = panel.findChild(QWidget, "productDetailsContent")
        self.productDetailsMeta = panel.findChild(QLabel, "productDetailsMeta")
        self.productDetailsPageButton = panel.findChild(QPushButton, "productDetailsPageButton")
        self.productDetailsEditButton = panel.findChild(QPushButton, "productDetailsEditButton")
        old_image = panel.findChild(QLabel, "productDetailsImage")
        content_layout = self.productDetailsContent.layout()

        # Keep rounded artwork rendering in Python while all panel geometry,
        # spacing and widget placement are editable in ProductDetailsPanel.ui.
        if old_image is not None and content_layout is not None:
            image_index = next(
                (i for i in range(content_layout.count())
                 if content_layout.itemAt(i).widget() is old_image),
                -1,
            )
            if image_index >= 0:
                content_layout.removeWidget(old_image)
                # Detach the Designer placeholder immediately: deleteLater() alone
                # leaves it briefly visible over the live details panel.
                old_image.hide()
                old_image.setParent(None)
                old_image.deleteLater()
                self.productDetailsImage = AspectPixmapLabel(
                    "No thumbnail available", self.productDetailsContent
                )
                self.productDetailsImage.setObjectName("productDetailsImage")
                self.productDetailsImage.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self.productDetailsImage.setMinimumHeight(220)
                self.productDetailsImage.setMaximumHeight(620)
                self.productDetailsImage.setSizePolicy(
                    QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
                )
                self.productDetailsImage.setWordWrap(True)
                content_layout.insertWidget(image_index, self.productDetailsImage, 1)
            else:
                self.productDetailsImage = old_image
        else:
            self.productDetailsImage = old_image

        self.productDetailsPageButton.clicked.connect(self.open_product_page_from_details)
        self.productDetailsEditButton.clicked.connect(self.edit_product_from_details)

        self.catalogueSplitter.addWidget(panel)
        self.catalogueSplitter.setStretchFactor(0, 3)
        self.catalogueSplitter.setStretchFactor(1, 2)
        self.catalogueSplitter.setSizes([650, 370])
        old_layout.addWidget(self.catalogueSplitter)

        # These optional controls live in dazCMSTab.ui so they can be moved or
        # removed in Designer without this method constructing extra widgets.
        self.sortByNameButton = self.ui.dazCMSTab.findChild(QPushButton, "sortByName")
        self.sortByStoreButton = self.ui.dazCMSTab.findChild(QPushButton, "sortByStore")
        self.sortByCreatorButton = self.ui.dazCMSTab.findChild(QPushButton, "sortByCreator")
        self.sortByStoreButton.clicked.connect(lambda: self.sort_catalogue_results("store"))
        if self.sortByCreatorButton is not None:
            self.sortByCreatorButton.clicked.connect(lambda: self.sort_catalogue_results("creator"))
        if self.sortByNameButton is not None:
            self.sortByNameButton.clicked.connect(lambda: self.sort_catalogue_results("name"))

        self.current_details_product_id = None

    def setup_product_collection_details_panel(self):
        """Add the same editable quick-summary panel to Product Collection."""
        tab = self.ui.productCatalogueTab
        self.collectionDetailsSplitter = QSplitter(Qt.Orientation.Horizontal, tab)
        self.collectionDetailsSplitter.setObjectName("collectionDetailsSplitter")
        self.collectionDetailsSplitter.setChildrenCollapsible(False)

        old_layout = tab.layout()
        left = QWidget(tab)
        left.setObjectName("collectionBrowserPane")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 8, 0)
        while old_layout.count():
            item = old_layout.takeAt(0)
            if item.widget() is not None:
                widget = item.widget()
                widget.setParent(left)
                left_layout.addWidget(widget)
            elif item.layout() is not None:
                child_layout = item.layout()
                child_layout.setParent(None)
                left_layout.addLayout(child_layout)
            else:
                left_layout.addItem(item)

        self.collectionDetailsSplitter.addWidget(left)
        panel = load_ui("ProductDetailsPanel.ui", self.collectionDetailsSplitter)
        self.collectionDetailsTitle = panel.findChild(QLabel, "productDetailsTitle")
        self.collectionDetailsHint = panel.findChild(QLabel, "productDetailsHint")
        self.collectionDetailsScroll = panel.findChild(QScrollArea, "productDetailsScroll")
        self.collectionDetailsContent = panel.findChild(QWidget, "productDetailsContent")
        self.collectionDetailsMeta = panel.findChild(QLabel, "productDetailsMeta")
        self.collectionDetailsPageButton = panel.findChild(QPushButton, "productDetailsPageButton")
        self.collectionDetailsEditButton = panel.findChild(QPushButton, "productDetailsEditButton")
        old_image = panel.findChild(QLabel, "productDetailsImage")
        content_layout = self.collectionDetailsContent.layout()

        # Keep the same rounded artwork widget used by the Catalogue panel.
        if old_image is not None and content_layout is not None:
            image_index = next(
                (i for i in range(content_layout.count())
                 if content_layout.itemAt(i).widget() is old_image),
                -1,
            )
            if image_index >= 0:
                content_layout.removeWidget(old_image)
                old_image.hide()
                old_image.setParent(None)
                old_image.deleteLater()
                self.collectionDetailsImage = AspectPixmapLabel(
                    "No thumbnail available", self.collectionDetailsContent
                )
                self.collectionDetailsImage.setObjectName("productDetailsImage")
                self.collectionDetailsImage.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self.collectionDetailsImage.setMinimumHeight(220)
                self.collectionDetailsImage.setMaximumHeight(620)
                self.collectionDetailsImage.setSizePolicy(
                    QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
                )
                self.collectionDetailsImage.setWordWrap(True)
                content_layout.insertWidget(image_index, self.collectionDetailsImage, 1)
            else:
                self.collectionDetailsImage = old_image
        else:
            self.collectionDetailsImage = old_image

        self.collectionDetailsPageButton.clicked.connect(
            self.open_collection_product_page_from_details
        )
        self.collectionDetailsEditButton.clicked.connect(
            self.edit_collection_product_from_details
        )
        self.collectionDetailsSplitter.addWidget(panel)
        self.collectionDetailsSplitter.setStretchFactor(0, 3)
        self.collectionDetailsSplitter.setStretchFactor(1, 2)
        self.collectionDetailsSplitter.setSizes([650, 370])
        old_layout.addWidget(self.collectionDetailsSplitter)

        self.current_collection_details_product_id = None
        self.view_stacks["collection"][1].itemClicked.connect(
            self.show_collection_product_details_from_grid
        )

    def update_collection_product_details_from_table(self):
        row = self.ui.collectionProductsTable.currentRow()
        if row < 0:
            return
        item = self.ui.collectionProductsTable.item(row, 0)
        if item is not None:
            self.show_collection_product_details(item.text())

    def show_collection_product_details_from_grid(self, item):
        if item is not None:
            self.show_collection_product_details(
                item.data(Qt.ItemDataRole.UserRole)
            )

    def show_collection_product_details(self, product_id):
        if product_id is None:
            return
        try:
            pid = int(product_id)
        except (TypeError, ValueError):
            return
        rows = self.db.rows("SELECT * FROM products WHERE id=?", (pid,))
        if not rows:
            return
        product = rows[0]
        self.current_collection_details_product_id = pid
        self.collectionDetailsTitle.setText(str(product["name"] or "Unnamed product"))
        store = self.display_product_store(product) or "Unknown store"
        creator = str(product["creator"] or "").strip()
        self.collectionDetailsHint.setText(store + (f"  ·  {creator}" if creator else ""))

        image_path = str(product["detail_image_path"] or "").strip()
        pixmap = QPixmap(image_path) if image_path and Path(image_path).is_file() else QPixmap()
        if pixmap.isNull():
            self.collectionDetailsImage.set_source_pixmap(QPixmap())
            self.collectionDetailsImage.setText("No large artwork available")
        else:
            self.collectionDetailsImage.setText("")
            self.collectionDetailsImage.set_source_pixmap(pixmap)

        fields = [
            ("Creator", creator),
            ("Store", store),
            ("Product ID", product["store_product_id"]),
            ("Store prefix", product["store_prefix"]),
            ("Type", product["category"]),
            ("Tags", self._display_tags_for_product(product)),
        ]
        self.collectionDetailsMeta.setText("\n".join(
            f"{label}: {str(value).strip() if value else '—'}" for label, value in fields
        ))
        self.collectionDetailsPageButton.setEnabled(True)
        self.collectionDetailsEditButton.setEnabled(True)

    def open_collection_product_page_from_details(self):
        if self.current_collection_details_product_id is not None:
            self.show_product_page(self.current_collection_details_product_id)

    def edit_collection_product_from_details(self):
        if self.current_collection_details_product_id is not None:
            self.edit_product_by_id(self.current_collection_details_product_id)

    def sort_catalogue_results(self, sort_by):
        """Sort the current catalogue result set in both text and thumbnail views."""
        rows = list(getattr(self, "result_rows", {}).get("catalogue", []))
        if not rows:
            return
        store_maps = self._store_lookup_maps()
        if sort_by == "store":
            rows.sort(key=lambda row: (
                self.display_product_store(row, store_maps).casefold(),
                str(row["store"] or "").casefold(),
            ))
            description = "store"
        elif sort_by == "creator":
            rows.sort(key=lambda row: str(row["creator"] or "").casefold())
            description = "creator"
        else:
            rows.sort(key=lambda row: str(row["name"] or "").casefold())
            description = "name"
        self.display_results("catalogue", rows)
        self.ui.statusLabel.setText(f"Catalogue sorted by {description} (A–Z).")

    def update_product_details_from_table(self):
        row = self.ui.productsTable.currentRow()
        if row < 0:
            return
        item = self.ui.productsTable.item(row, 0)
        if item is not None:
            self.show_product_details(item.text())

    def show_product_details_from_grid(self, item):
        if item is not None:
            self.show_product_details(item.data(Qt.ItemDataRole.UserRole))

    def show_product_details(self, product_id):
        if product_id is None:
            return
        try:
            pid = int(product_id)
        except (TypeError, ValueError):
            return
        rows = self.db.rows("SELECT * FROM products WHERE id=?", (pid,))
        if not rows:
            return
        product = rows[0]
        self.current_details_product_id = pid
        self.productDetailsTitle.setText(str(product["name"] or "Unnamed product"))
        store = self.display_product_store(product) or "Unknown store"
        creator = str(product["creator"] or "").strip()
        self.productDetailsHint.setText(store + (f"  ·  {creator}" if creator else ""))

        # Large-image panels must never fall back to small CMS thumbnails.
        image_path = str(product["detail_image_path"] or "").strip()
        pixmap = QPixmap(image_path) if image_path and Path(image_path).is_file() else QPixmap()
        if pixmap.isNull():
            self.productDetailsImage.set_source_pixmap(QPixmap())
            self.productDetailsImage.setText("No large artwork available")
        else:
            self.productDetailsImage.setText("")
            self.productDetailsImage.set_source_pixmap(pixmap)

        fields = [
            ("Creator", creator),
            ("Store", store),
            ("Product ID", product["store_product_id"]),
            ("Store prefix", product["store_prefix"]),
            ("Type", product["category"]),
            ("Tags", self._display_tags_for_product(product)),
        ]
        self.productDetailsMeta.setText("\n".join(
            f"{label}: {str(value).strip() if value else '—'}" for label, value in fields
        ))
        self.productDetailsPageButton.setEnabled(True)
        self.productDetailsEditButton.setEnabled(True)

    def show_product_page(self, product_id):
        if product_id is None:
            return
        try:
            pid = int(product_id)
        except (TypeError, ValueError):
            return
        dialog = ProductDetailsDialog(self, pid, self.ui)
        self._product_details_dialogs.append(dialog)
        try:
            dialog.exec()
        finally:
            if dialog in self._product_details_dialogs:
                self._product_details_dialogs.remove(dialog)

    def show_product_page_from_table(self, table, row):
        item = table.item(row, 0) if row >= 0 else None
        if item is not None:
            self.show_product_page(item.text())

    def open_product_page_from_details(self):
        if self.current_details_product_id is not None:
            self.show_product_page(self.current_details_product_id)

    def edit_product_from_details(self):
        if self.current_details_product_id is not None:
            self.edit_product_by_id(self.current_details_product_id)

    def add_tags_tab(self):
        """Load the separately designed, product-first Tags tab."""
        from tags_tab import TagsTabController

        self.tags_tab_controller = TagsTabController(self, load_ui)
        self.ui.mainTabs.addTab(self.tags_tab_controller.widget, "Tags")

    def add_thumbnail_cache_tab(self):
        """Load the Designer-built Thumbnail Cache tab and connect its behaviour."""
        # Replace the Designer placeholder instead of appending a duplicate tab.
        placeholder = self.ui.thumbnailCacheTab
        index = self.ui.mainTabs.indexOf(placeholder)
        if index < 0:
            raise RuntimeError("MainWindow.ui is missing the Thumbnail Cache tab placeholder.")
        self.thumbnailCacheTab = load_ui("ThumbnailCacheTab.ui")
        self.ui.mainTabs.removeTab(index)
        self.ui.mainTabs.insertTab(index, self.thumbnailCacheTab, "Thumbnail Cache")
        placeholder.deleteLater()
        self.ui.thumbnailCacheTab = self.thumbnailCacheTab
        self.thumbnailCacheUpdateButton = self.thumbnailCacheTab.findChild(
            QPushButton, "thumbnailCacheUpdateButton"
        )
        self.thumbnailCacheCleanButton = self.thumbnailCacheTab.findChild(
            QPushButton, "thumbnailCacheCleanButton"
        )
        self.thumbnailCacheProgress = self.thumbnailCacheTab.findChild(
            QProgressBar, "thumbnailCacheProgress"
        )
        self.thumbnailCacheStatus = self.thumbnailCacheTab.findChild(
            QLabel, "thumbnailCacheStatus"
        )
        if any(widget is None for widget in (
            self.thumbnailCacheUpdateButton, self.thumbnailCacheCleanButton,
            self.thumbnailCacheProgress, self.thumbnailCacheStatus,
        )):
            raise RuntimeError("ThumbnailCacheTab.ui is missing one or more required widgets.")
        self.thumbnailCacheProgress.setRange(0, 100)
        self.thumbnailCacheProgress.setValue(0)
        self.thumbnailCacheUpdateButton.clicked.connect(self.update_thumbnail_cache)
        self.thumbnailCacheCleanButton.clicked.connect(self.clean_thumbnail_cache)

        # Large product artwork is managed separately from the small thumbnail cache.
        self.largeArtworkScanButton = QPushButton("Scan Folder for Large Product Artwork", self.thumbnailCacheTab)
        self.largeArtworkScanButton.setToolTip(
            "Recursively scan a folder and match image filenames to products. "
            "Only fills missing large-artwork assignments; it does not change small thumbnails."
        )
        layout = self.thumbnailCacheTab.layout()
        if layout is not None:
            layout.addWidget(self.largeArtworkScanButton)
        self.largeArtworkScanButton.clicked.connect(self.scan_large_product_artwork)

    def scan_large_product_artwork(self):
        """Match large artwork by supported product-ID and exact product-name filename patterns."""
        folder = QFileDialog.getExistingDirectory(
            self.ui, "Choose folder containing large product artwork", str(Path.home())
        )
        if not folder:
            return

        root = Path(folder)
        image_exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
        try:
            self.thumbnailCacheStatus.setText("Scanning artwork folder…")
            QApplication.processEvents()
            image_files = [
                path for path in root.rglob("*")
                if path.is_file() and path.suffix.casefold() in image_exts
            ]
        except (OSError, PermissionError) as exc:
            QMessageBox.warning(self.ui, "Large Artwork Scan", f"Could not scan the selected folder.\n\n{exc}")
            return

        products = self.db.rows(
            "SELECT id, name, store_product_id, detail_image_path FROM products "
            "WHERE UPPER(TRIM(name)) <> 'LOCAL USER' ORDER BY name COLLATE NOCASE"
        )
        by_number = {}
        by_name = {}
        for product in products:
            number = self.numeric_product_id(product["store_product_id"])
            if number:
                by_number.setdefault(number, []).append(product)
            name_key = self.filename_key(product["name"])
            if name_key:
                by_name.setdefault(name_key, []).append(product)

        matched = skipped_existing = ambiguous = unmatched = 0
        report = []
        for index, image_path in enumerate(image_files, 1):
            if index == 1 or index % 100 == 0:
                self.thumbnailCacheStatus.setText(
                    f"Checking artwork filenames: {index:,} of {len(image_files):,}…"
                )
                QApplication.processEvents()

            stem = image_path.stem
            # Pattern 1: any configured store prefix followed by a product number and name
            id_match = re.match(r"^[A-Za-z]+0*(\d+)-\d+_(.+)$", stem)
            # Pattern 3: 92894 (filename contains only the product number)
            number_only_match = re.match(r"^0*(\d+)$", stem)
            candidate_products = []
            if id_match:
                number = str(int(id_match.group(1)))
                filename_name_key = self.filename_key(id_match.group(2))
                numbered = by_number.get(number, [])
                if filename_name_key:
                    candidate_products = [
                        product for product in numbered
                        if self.filename_key(product["name"]) == filename_name_key
                    ]
                    # A number + name is strong evidence, but allow a unique ID match
                    # when the vendor's filename name differs slightly from catalogue text.
                    if not candidate_products and len(numbered) == 1:
                        candidate_products = numbered
                elif len(numbered) == 1:
                    candidate_products = numbered
            elif number_only_match:
                candidate_products = by_number.get(str(int(number_only_match.group(1))), [])
            else:
                # Pattern 2: product name only, matched exactly after punctuation/spacing
                # normalization. Do not use fuzzy matching for automatic assignments.
                candidate_products = by_name.get(self.filename_key(stem), [])

            if len(candidate_products) != 1:
                if len(candidate_products) > 1:
                    ambiguous += 1
                    report.append(f"Ambiguous: {image_path.name}")
                else:
                    unmatched += 1
                    report.append(f"Unmatched: {image_path.name}")
                continue

            product = candidate_products[0]
            current_path = str(product["detail_image_path"] or "").strip()
            if current_path:
                skipped_existing += 1
                continue

            self.db.execute(
                "UPDATE products SET detail_image_path=? WHERE id=?",
                (str(image_path.resolve()), product["id"])
            )
            matched += 1

        self.refresh_all()
        summary = (
            f"Large artwork scan complete.\n\n"
            f"Images found: {len(image_files):,}\n"
            f"Products assigned large artwork: {matched:,}\n"
            f"Existing large-artwork assignments preserved: {skipped_existing:,}\n"
            f"Ambiguous filenames: {ambiguous:,}\n"
            f"Unmatched filenames: {unmatched:,}"
        )
        if report:
            summary += "\n\nFirst unmatched/ambiguous filenames:\n" + "\n".join(report[:20])
            if len(report) > 20:
                summary += f"\n…and {len(report) - 20:,} more."
        self.thumbnailCacheStatus.setText(
            f"Large artwork scan: {matched:,} assigned; {skipped_existing:,} existing assignments preserved; "
            f"{ambiguous:,} ambiguous; {unmatched:,} unmatched."
        )
        QMessageBox.information(self.ui, "Large Artwork Scan", summary)

    def _start_thumbnail_cache_operation(self, mode):
        if getattr(self, "_thumbnail_cache_worker_active", False):
            return
        try:
            # Exclude the synthetic CMS LOCAL USER row from thumbnail checks.
            rows = self.db.rows(
                "SELECT id, name, thumbnail_path, cms_thumbnail_path FROM products "
                "WHERE UPPER(TRIM(name)) <> 'LOCAL USER' ORDER BY name COLLATE NOCASE"
            )
        except Exception as exc:
            QMessageBox.critical(self.ui, "Thumbnail Cache", f"Could not read catalogue products.\\n\\n{exc}")
            return

        self._thumbnail_cache_worker_active = True
        self.thumbnailCacheUpdateButton.setEnabled(False)
        self.thumbnailCacheCleanButton.setEnabled(False)
        self.thumbnailCacheProgress.setRange(0, max(1, len(rows)))
        self.thumbnailCacheProgress.setValue(0)
        self.thumbnailCacheStatus.setText(
            "Preparing thumbnail cache…" if mode == "update" else "Checking for obsolete cached images…"
        )

        worker = ThumbnailCacheWorker(mode, rows)
        worker.signals.progress.connect(self._thumbnail_cache_progress)
        worker.signals.finished.connect(self._thumbnail_cache_finished)
        # Keep Python wrappers alive until the worker has completed.
        if not hasattr(self, "_thumbnail_cache_workers"):
            self._thumbnail_cache_workers = []
        self._thumbnail_cache_workers.append(worker)
        worker.signals.finished.connect(lambda *_args, w=worker: self._release_thumbnail_cache_worker(w))
        QThreadPool.globalInstance().start(worker)

    @Slot(str, int, int, str)
    def _thumbnail_cache_progress(self, mode, completed, total, message):
        self.thumbnailCacheProgress.setRange(0, max(1, total))
        self.thumbnailCacheProgress.setValue(completed)
        self.thumbnailCacheStatus.setText(message)

    @Slot(str, int, int, str)
    def _thumbnail_cache_finished(self, mode, result_count, issue_count, message):
        self._thumbnail_cache_worker_active = False
        self.thumbnailCacheUpdateButton.setEnabled(True)
        self.thumbnailCacheCleanButton.setEnabled(True)
        self.thumbnailCacheProgress.setRange(0, 1)
        self.thumbnailCacheProgress.setValue(1)
        self.thumbnailCacheStatus.setText(message)

    def _release_thumbnail_cache_worker(self, worker):
        workers = getattr(self, "_thumbnail_cache_workers", [])
        if worker in workers:
            workers.remove(worker)

    def update_thumbnail_cache(self):
        self._start_thumbnail_cache_operation("update")

    def clean_thumbnail_cache(self):
        choice = QMessageBox.question(
            self.ui,
            "Remove Obsolete Cache Images",
            "This will delete cached thumbnail files that are no longer referenced by the current catalogue, "
            "including cache files for products that have been removed. Original product images and catalogue "
            "records will not be deleted. Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if choice == QMessageBox.StandardButton.Yes:
            self._start_thumbnail_cache_operation("clean")

    def add_view_switches(self):
        """Wire the Designer-built text/thumbnail controls to the existing result data."""
        self.view_stacks = {}
        self.result_rows = {}
        specs = (
            ("catalogue", self.ui.dazCMSTab, "productsTable",
             "catalogueResultsStack", "catalogueThumbnailGrid", "catalogueViewModeCombo"),
            ("collection", self.ui.productCatalogueTab, "collectionProductsTable",
             "collectionResultsStack", "collectionThumbnailGrid", "collectionViewModeCombo"),
            ("advanced", self.ui.advancedSearchTab, "advancedResultsTable",
             "advancedResultsStack", "advancedThumbnailGrid", "advancedViewModeCombo"),
            ("browse", self.ui.browseTab, "browseResultsTable",
             "browseResultsStack", "browseThumbnailGrid", "browseViewModeCombo"),
        )
        for key, tab, table_name, stack_name, grid_name, mode_name in specs:
            table = tab.findChild(QTableWidget, table_name)
            stack = tab.findChild(QStackedWidget, stack_name)
            grid = tab.findChild(QListWidget, grid_name)
            mode = tab.findChild(QComboBox, mode_name)
            if any(widget is None for widget in (table, stack, grid, mode)):
                raise RuntimeError(
                    f"The {key} tab UI is missing its results table, view stack, thumbnail grid, or view selector."
                )
            grid.setViewMode(QListWidget.ViewMode.IconMode)
            grid.setResizeMode(QListWidget.ResizeMode.Adjust)
            grid.setMovement(QListWidget.Movement.Static)
            grid.setIconSize(QSize(120, 120))
            grid.setGridSize(QSize(170, 175))
            mode.currentIndexChanged.connect(stack.setCurrentIndex)
            mode.currentIndexChanged.connect(
                lambda index, k=key: self.populate_thumbnail_grid(k) if index == 1 else None
            )
            self.view_stacks[key] = (stack, grid, mode)

        # Tags uses the same batched thumbnail loader and persistent cache as the other result tabs.
        tags_controller = getattr(self, "tags_tab_controller", None)
        if tags_controller is not None:
            stack = tags_controller.ui.tagsProductResultsStack
            grid = tags_controller.ui.tagsThumbnailGrid
            mode = tags_controller.ui.tagsViewModeCombo
            grid.setViewMode(QListWidget.ViewMode.IconMode)
            grid.setResizeMode(QListWidget.ResizeMode.Adjust)
            grid.setMovement(QListWidget.Movement.Static)
            grid.setIconSize(QSize(120, 120))
            grid.setGridSize(QSize(170, 175))
            mode.currentIndexChanged.connect(stack.setCurrentIndex)
            mode.currentIndexChanged.connect(
                lambda index: self.populate_thumbnail_grid("tags") if index == 1 else None
            )
            self.view_stacks["tags"] = (stack, grid, mode)
            self.result_rows["tags"] = tags_controller._visible_products
            grid.itemDoubleClicked.connect(tags_controller._open_clicked_thumbnail)

        # Table double-click handlers are installed in __init__; thumbnail grids are wired below.
        for key, (_, grid, _) in self.view_stacks.items():
            # In the Tags thumbnail view, a single click opens the tag editor;
            # do not also route a double-click to the product details dialog.
            if key != "tags":
                grid.itemDoubleClicked.connect(
                    lambda item, k=key: self.show_product_page(item.data(Qt.ItemDataRole.UserRole))
                )
        catalogue_view = self.view_stacks.get("catalogue")
        if catalogue_view:
            catalogue_view[1].itemClicked.connect(self.show_product_details_from_grid)

    def display_results(self, key, rows):
        table_name = {"catalogue":"productsTable", "advanced":"advancedResultsTable", "browse":"browseResultsTable"}.get(key)
        if table_name:
            self.fill_table(getattr(self.ui, table_name), rows)
        if key in self.view_stacks:
            self.result_rows[key] = list(rows)
            stack, _grid, _mode = self.view_stacks[key]
            if stack.currentIndex() == 1:
                self.populate_thumbnail_grid(key)

    def populate_thumbnail_grid(self, key):
        if key not in self.view_stacks:
            return

        grid = self.view_stacks[key][1]
        rows = self.result_rows.get(key, [])
        loaded_rows = getattr(self, "_thumbnail_grid_rows", None)
        if loaded_rows is None:
            loaded_rows = self._thumbnail_grid_rows = {}
        if loaded_rows.get(key) is rows and grid.count() == len(rows):
            return

        generations = getattr(self, "_thumbnail_load_generations", None)
        if generations is None:
            generations = self._thumbnail_load_generations = {}
        generation = generations.get(key, 0) + 1
        generations[key] = generation

        # Build the full grid of lightweight placeholders immediately, so the
        # scrollbar is stable while images are prepared on background threads.
        grid.setUpdatesEnabled(False)
        grid.clear()
        for row in rows:
            name = str(row["name"] or "Unnamed product")
            item = QListWidgetItem("🖼\n" + name)
            item.setData(Qt.ItemDataRole.UserRole, int(row["id"]))
            grid.addItem(item)
        grid.setUpdatesEnabled(True)
        grid.viewport().update()
        loaded_rows[key] = rows

        pool = getattr(self, "_thumbnail_thread_pool", None)
        if pool is None:
            pool = self._thumbnail_thread_pool = QThreadPool.globalInstance()
        self._thumbnail_grid_receivers = getattr(self, "_thumbnail_grid_receivers", {})
        receiver = ThumbnailGridReceiver(self, key, grid, rows, generation, parent=grid)
        self._thumbnail_grid_receivers[key] = receiver
        self._load_thumbnail_batch(key, rows, generation, 0, receiver)

    def _load_thumbnail_batch(self, key, rows, generation, start, receiver):
        if generation != getattr(self, "_thumbnail_load_generations", {}).get(key):
            return
        if key not in self.view_stacks or self.result_rows.get(key) is not rows:
            return
        batch_size = 12
        worker = ThumbnailBatchWorker(generation, start, rows[start:start + batch_size])
        worker.signals.finished.connect(receiver.receive)
        self._thumbnail_thread_pool.start(worker)

    def edit_product_by_id(self, pid):
        if pid is None: return
        dialog = ProductDialog(self.db, self.ui, int(pid))
        dialog.main_window = self
        dialog.ui.main_controller = self
        # Populate again now that the controller is available, so legacy numeric
        # store IDs are resolved to their display names in the product form.
        dialog.populate()

        if dialog.exec() == QDialog.DialogCode.Accepted: self.refresh_all()

    def selected_id(self, table):
        row = table.currentRow()
        item = table.item(row, 0) if row >= 0 else None
        return int(item.text()) if item else None

    def add_product(self):
        self.ui.mainTabs.setCurrentWidget(self.addProductTab)
        self.clear_add_form()
        self.add_form.ui.setWindowTitle("Add Product")
        self.add_form.ui.dialogHeading.setText("Add Product")

    def delete_product(self):
        # Thumbnail selections live in the active QListWidget, not productsTable.
        pid = None
        catalogue_view = getattr(self, "view_stacks", {}).get("catalogue")
        if catalogue_view:
            stack, grid, _mode = catalogue_view
            if stack.currentIndex() == 1:
                item = grid.currentItem()
                if item is not None:
                    try:
                        pid = int(item.data(Qt.ItemDataRole.UserRole))
                    except (TypeError, ValueError):
                        pid = None
            else:
                pid = self.selected_id(self.ui.productsTable)
        else:
            pid = self.selected_id(self.ui.productsTable)

        if pid is None:
            QMessageBox.information(self.ui, "Select a product", "Select a product to delete.")
            return
        answer = QMessageBox.question(self.ui, "Delete product", "Delete this catalogue entry? The archive files on disk will not be deleted.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.db.execute("DELETE FROM archives WHERE product_id=?", (pid,))
        self.db.execute("DELETE FROM products WHERE id=?", (pid,))
        self.refresh_all()
        self.ui.statusLabel.setText("Product entry deleted; source archive files were left untouched.")

    def _daz_clients_are_running(self):
        """Return True if DAZ Studio or DIM appears to be running on Windows."""
        if os.name != "nt":
            return False
        process_names = (
            "DAZStudio.exe",
            "DAZStudioPublicBuild.exe",
            "DAZInstallManager.exe",
            "InstallManager.exe",
        )
        for process_name in process_names:
            try:
                result = subprocess.run(
                    ["tasklist", "/FI", f"IMAGENAME eq {process_name}", "/FO", "CSV", "/NH"],
                    capture_output=True, text=True, timeout=5,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except Exception as exc:
                # Fail safe: if we cannot confirm the clients are closed, do not stop CMS.
                return True
            output = (result.stdout or "").casefold()
            if result.returncode == 0 and output.lstrip().startswith(f'"{process_name.casefold()}"'):
                return True
        return False

    def shutdown_owned_cms(self):
        """Stop only the DAZ CMS process launched by this catalogue instance."""
        if (
            os.name != "nt"
            or not self._cms_started_by_this_app
            or self._cms_started_executable is None
            or self._cms_started_data_dir is None
        ):
            return

        # Use the exact cluster this instance launched, not settings that may have
        # changed while the catalogue was running.
        executable = self._cms_started_executable
        data_dir = self._cms_started_data_dir
        pid_file = data_dir / "postmaster.pid"
        if not pid_file.is_file():
            return

        # Do not stop the CMS while DAZ Studio or DIM may still be using it.
        if self._daz_clients_are_running():
            return

        pg_ctl = executable.with_name("pg_ctl.exe")
        if not pg_ctl.is_file():
            return

        command = [str(pg_ctl), "-D", str(data_dir), "stop", "-m", "fast", "-w", "-t", "20"]
        try:
            subprocess.run(
                command,
                cwd=str(executable.parent),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=25,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                check=False,
            )
        except Exception:
            # Shutdown is best-effort; never prevent the catalogue from exiting.
            pass

    def show(self):
        self.ui.show()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("3D Content Catalogue")

    # Validate the bundled reference database before any startup mode can create
    # or modify catalogue/settings databases. This is shared data for category
    # browsing, tag suggestions, and CMS metadata filtering, regardless of the
    # selected catalogue backend or import mode.
    try:
        from reference_data import load_reference_data
        load_reference_data()
    except Exception as exc:
        QMessageBox.critical(
            None,
            "Reference data error",
            f"The application cannot start because its bundled reference data is unavailable or invalid.\n\n{exc}",
        )
        return 1

    startup_backend_override = None

    while True:
        try:
            window = MainWindow(startup_backend_override=startup_backend_override)
            break
        except Exception as exc:
            # If the saved backend is MariaDB but the server is unavailable, offer
            # recovery choices instead of making the whole catalogue unusable.
            try:
                saved_settings = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError):
                saved_settings = {}

            if saved_settings.get("backend", "SQLite") == "MariaDB" and startup_backend_override is None:
                dialog = QMessageBox()
                dialog.setIcon(QMessageBox.Icon.Warning)
                dialog.setWindowTitle("Database connection failed")
                dialog.setText("The catalogue could not connect to MariaDB.")
                dialog.setInformativeText(
                    f"{exc}\n\nYou can retry the connection, open the catalogue with SQLite "
                    "for this session, or exit. Your saved MariaDB settings will not be changed "
                    "unless you explicitly save settings while using SQLite."
                )
                retry_button = dialog.addButton("Retry", QMessageBox.ButtonRole.AcceptRole)
                sqlite_button = dialog.addButton(
                    "Use SQLite for this session", QMessageBox.ButtonRole.ActionRole
                )
                dialog.addButton("Exit", QMessageBox.ButtonRole.RejectRole)
                dialog.exec()
                clicked = dialog.clickedButton()
                if clicked is retry_button:
                    continue
                if clicked is sqlite_button:
                    startup_backend_override = "SQLite"
                    continue
                return 1

            QMessageBox.critical(None, "Startup error", f"{exc}\n\n{traceback.format_exc()}")
            return 1

    window.ui.showMaximized()
    app.aboutToQuit.connect(window.shutdown_owned_cms)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())