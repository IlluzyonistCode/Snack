import sqlite3
import time
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse

from config import AppConfig, BrowserConfig, CookieConfig, StorageConfig
from detect import ProfileDetector, Profile
from display import ConsoleDisplay, DisplayConfig
from leveldb import Snappy
from model import Cookie, StorageEntry, Validation


class FirefoxBackend:

    def __init__(self, display=ConsoleDisplay(DisplayConfig), config=AppConfig,
                 browser_config=BrowserConfig, cookie_config=CookieConfig,
                 storage_config=StorageConfig):
        self.display = display
        self.config = config
        self.browser_config = browser_config
        self.cookie_config = cookie_config
        self.storage_config = storage_config
        self.detector = ProfileDetector(display, config, browser_config)
        self.snappy = Snappy(display)
        self.validation = Validation()

    def find_profiles(self):
        return self.detector.detect_firefox()

    def find_active_profile(self):
        return self.detector.find_active_firefox_profile()

    def _connect(self, db_path):
        try:
            conn = sqlite3.connect(str(db_path))
            return conn
        except sqlite3.Error as e:
            self.display.print_error(f'Could not open database: {e}')
            return None

    def _get_schema_version(self, conn):
        cur = conn.cursor()
        cur.execute('PRAGMA user_version')
        row = cur.fetchone()
        return row[0] if row else 0

    def _get_table_columns(self, conn, table):
        cur = conn.cursor()
        cur.execute(f'PRAGMA table_info({table})')
        return {row[1] for row in cur.fetchall()}

    def read_cookies(self, profile, domain_filter=None):
        db_path = profile.path / 'cookies.sqlite'
        if not db_path.exists():
            self.display.print_error(f'cookies.sqlite not found in {profile.label()}')
            return []

        conn = self._connect(db_path)
        if conn is None:
            return []

        try:
            cur = conn.cursor()
            columns = self._get_table_columns(conn, 'moz_cookies')

            query = 'SELECT name, value, host, path, expiry, lastAccessed, creationTime, isSecure, isHttpOnly, sameSite, schemeMap, originAttributes FROM moz_cookies'
            params = ()
            if domain_filter and domain_filter != '*':
                query += ' WHERE host LIKE ?'
                params = (f'%{domain_filter}%',)

            cur.execute(query, params)
            rows = cur.fetchall()

            cookies = []
            for row in rows:
                cookie = Cookie(
                    name=row[0],
                    value=row[1],
                    host=row[2],
                    path=row[3],
                    expiry=row[4],
                    last_accessed=row[5],
                    creation_time=row[6],
                    is_secure=row[7],
                    is_http_only=row[8],
                    same_site=row[9] if len(row) > 9 else 1,
                    scheme_map=row[10] if len(row) > 10 else 3,
                    origin_attributes=row[11] if len(row) > 11 else '',
                )
                cookies.append(cookie)

            self.display.print_success(f'Read {len(cookies)} cookies from {profile.label()}')
            return cookies
        except sqlite3.Error as e:
            self.display.print_error(f'Could not read cookies: {e}')
            return []
        finally:
            conn.close()

    def write_cookies(self, profile, cookies, mode='merge'):
        db_path = profile.path / 'cookies.sqlite'
        if not db_path.exists():
            self.display.print_error(f'cookies.sqlite not found in {profile.label()}')
            return 0

        from safety import SafetyGuard
        guard = SafetyGuard(self.display)
        guard.create_backup(db_path)

        conn = self._connect(db_path)
        if conn is None:
            return 0

        try:
            schema_version = self._get_schema_version(conn)
            self.display.print_info(f'Schema version: {schema_version}')

            columns = self._get_table_columns(conn, 'moz_cookies')
            ordered_cols = [c for c in self.cookie_config.COLUMN_ORDER_COOKIES if c in columns]

            cur = conn.cursor()

            if mode == 'replace':
                cur.execute('DELETE FROM moz_cookies')
                self.display.print_info(f'Cleared {cur.rowcount} existing cookies')

            placeholders = ', '.join('?' for _ in ordered_cols)
            col_list = ', '.join(ordered_cols)
            insert_sql = f'INSERT OR REPLACE INTO moz_cookies ({col_list}) VALUES ({placeholders})'

            now_us = int(time.time() * 1_000_000)
            inserted = 0
            errors = 0

            for cookie in cookies:
                row = self._build_cookie_row(cookie, schema_version, columns, now_us)
                params = [row[c] for c in ordered_cols]
                try:
                    cur.execute(insert_sql, params)
                    inserted += 1
                except sqlite3.Error:
                    errors += 1

            conn.commit()
            self.display.print_success(f'Inserted {inserted} cookies ({errors} errors)')
            return inserted
        except sqlite3.Error as e:
            self.display.print_error(f'Could not write cookies: {e}')
            return 0
        finally:
            conn.close()

    def _build_cookie_row(self, cookie, schema_version, columns, now_us):
        if schema_version >= self.cookie_config.EXPIRY_MS_SCHEMA_VERSION:
            expiry = cookie.expiry * 1000 if cookie.expiry > 0 else 0
        else:
            expiry = cookie.expiry

        is_session = 1 if cookie.expiry <= 0 else 0

        return {
            self.cookie_config.COLUMN_NAME: cookie.name,
            self.cookie_config.COLUMN_VALUE: cookie.value,
            self.cookie_config.COLUMN_HOST: cookie.host,
            self.cookie_config.COLUMN_PATH: cookie.path,
            self.cookie_config.COLUMN_EXPIRY: expiry,
            self.cookie_config.COLUMN_LAST_ACCESSED: now_us,
            self.cookie_config.COLUMN_CREATION_TIME: now_us,
            self.cookie_config.COLUMN_IS_SECURE: cookie.is_secure,
            self.cookie_config.COLUMN_IS_HTTP_ONLY: cookie.is_http_only,
            self.cookie_config.COLUMN_IS_SESSION: is_session,
            self.cookie_config.COLUMN_SCHEME: 0,
            self.cookie_config.COLUMN_SAME_SITE: cookie.same_site,
            self.cookie_config.COLUMN_RAW_SAME_SITE: cookie.same_site,
            self.cookie_config.COLUMN_SCHEME_MAP: cookie.scheme_map,
            self.cookie_config.COLUMN_SOURCE_SCHEME: 0,
            self.cookie_config.COLUMN_SOURCE_PORT: 0,
            self.cookie_config.COLUMN_ORIGIN_ATTRIBUTES: cookie.origin_attributes,
            self.cookie_config.COLUMN_IN_BROWSER_ELEMENT: 0,
        }

    def delete_cookie(self, profile, host, name, path):
        db_path = profile.path / 'cookies.sqlite'
        conn = self._connect(db_path)
        if conn is None:
            return False

        try:
            cur = conn.cursor()
            cur.execute('DELETE FROM moz_cookies WHERE host=? AND name=? AND path=?',
                       (host, name, path))
            conn.commit()
            deleted = cur.rowcount
            if deleted:
                self.display.print_success(f'Deleted {deleted} cookie(s)')
            return deleted > 0
        except sqlite3.Error as e:
            self.display.print_error(f'Could not delete cookie: {e}')
            return False
        finally:
            conn.close()

    def add_cookie(self, profile, cookie):
        return self.write_cookies(profile, [cookie], mode='merge')

    def read_storage(self, profile, origin_filter=None):
        storage_default = profile.path / 'storage' / 'default'
        if not storage_default.exists():
            self.display.print_warning(f'No LSNG storage in {profile.label()}')
            return {}

        storage = {}
        total_keys = 0

        for origin_dir in sorted(storage_default.iterdir()):
            if not origin_dir.is_dir():
                continue

            origin = self._dir_name_to_origin(origin_dir.name)
            if origin is None:
                continue
            if origin_filter and origin_filter != '*':
                if origin_filter not in origin:
                    continue

            ls_db = origin_dir / self.storage_config.LS_DIR_NAME / self.storage_config.LS_DB_NAME
            if not ls_db.exists():
                continue

            entries = self._read_lsng_database(ls_db, origin)
            if entries:
                storage[origin] = entries
                total_keys += len(entries)

        self.display.print_success(f'Read {total_keys} LS keys from {len(storage)} origins')
        return storage

    def _read_lsng_database(self, db_path, origin):
        conn = self._connect(db_path)
        if conn is None:
            return {}

        try:
            cur = conn.cursor()
            cur.execute('SELECT key, utf16_length, conversion_type, compression_type, last_access_time, value FROM data')
            rows = cur.fetchall()
            entries = {}
            for row in rows:
                key = row[0]
                compression_type = row[3]
                value_bytes = row[5]

                if compression_type == self.storage_config.COMPRESSION_SNAPPY:
                    value_bytes = self.snappy.decompress(value_bytes)

                value_str = self._decode_value(value_bytes)
                entries[key] = value_str
            return entries
        except sqlite3.Error as e:
            self.display.print_error(f'Could not read LSNG: {e}')
            return {}
        finally:
            conn.close()

    def _decode_value(self, value_bytes):
        if not value_bytes:
            return ''
        if len(value_bytes) >= 2 and len(value_bytes) % 2 == 0:
            zero_count = value_bytes[1::2].count(0)
            if zero_count > len(value_bytes) // self.storage_config.UTF16_DETECTION_RATIO:
                try:
                    return value_bytes.decode('utf-16-le', errors='replace')
                except Exception:
                    pass
        try:
            return value_bytes.decode('utf-8', errors='replace')
        except Exception:
            return value_bytes.decode('latin-1', errors='replace')

    def write_storage(self, profile, storage_data, mode='replace'):
        storage_default = profile.path / 'storage' / 'default'
        storage_default.mkdir(parents=True, exist_ok=True)

        from safety import SafetyGuard
        guard = SafetyGuard(self.display)

        total_inserted = 0
        total_errors = 0
        domains_written = 0
        domains_skipped = 0
        keys_skipped = 0

        origins = list(storage_data.items())
        for i, (origin, items) in enumerate(origins):
            self.display.print_progress(i + 1, len(origins), 'Writing LSNG')

            origin_dir_name = self.detector.make_origin_dir_name(origin)
            if origin_dir_name is None:
                domains_skipped += 1
                keys_skipped += len(items)
                continue

            clean_items = {}
            for k, v in items.items():
                if self.validation.is_valid_ls_key(k):
                    clean_items[k] = v
                else:
                    keys_skipped += 1

            if not clean_items:
                domains_skipped += 1
                continue

            origin_dir = storage_default / origin_dir_name
            ls_dir = origin_dir / self.storage_config.LS_DIR_NAME
            data_db = ls_dir / self.storage_config.LS_DB_NAME

            if data_db.exists():
                guard.create_backup(data_db)

            try:
                inserted, errors = self._write_lsng_database(data_db, origin, clean_items)
                total_inserted += inserted
                total_errors += errors
                domains_written += 1
            except Exception as e:
                self.display.print_error(f'Error writing {origin_dir_name}: {e}')
                domains_skipped += 1

        self.display.print_success(f'Domains written: {domains_written} | Keys: {total_inserted} | Errors: {total_errors}')
        if domains_skipped:
            self.display.print_warning(f'Skipped: {domains_skipped} domains, {keys_skipped} keys')
        return total_inserted

    def _write_lsng_database(self, db_path, origin, items):
        db_path.parent.mkdir(parents=True, exist_ok=True)

        conn = self._connect(db_path)
        if conn is None:
            return 0, 0

        try:
            cur = conn.cursor()
            cur.execute('''CREATE TABLE IF NOT EXISTS database(
                origin TEXT NOT NULL,
                usage INTEGER NOT NULL DEFAULT 0,
                last_vacuum_time INTEGER NOT NULL DEFAULT 0,
                last_analyze_time INTEGER NOT NULL DEFAULT 0,
                last_vacuum_size INTEGER NOT NULL DEFAULT 0)''')
            cur.execute('''CREATE TABLE IF NOT EXISTS data(
                key TEXT PRIMARY KEY,
                utf16_length INTEGER NOT NULL,
                conversion_type INTEGER NOT NULL,
                compression_type INTEGER NOT NULL,
                last_access_time INTEGER NOT NULL DEFAULT 0,
                value BLOB NOT NULL)''')

            cur.execute('DELETE FROM data')
            cur.execute('DELETE FROM database')

            now_us = int(time.time() * 1_000_000)
            total_usage = 0
            inserted = 0
            errors = 0

            for key, value_str in items.items():
                utf16_len, conv_type, comp_type, value_bytes = self._prepare_value(value_str)
                try:
                    cur.execute('''INSERT OR REPLACE INTO data
                        (key, utf16_length, conversion_type, compression_type, last_access_time, value)
                        VALUES (?, ?, ?, ?, ?, ?)''',
                        (key, utf16_len, conv_type, comp_type, now_us, value_bytes))
                    total_usage += len(key.encode('utf-8')) + len(value_bytes)
                    inserted += 1
                except sqlite3.Error:
                    errors += 1

            cur.execute('''INSERT INTO database
                (origin, usage, last_vacuum_time, last_analyze_time, last_vacuum_size)
                VALUES (?, ?, 0, 0, 0)''', (origin, total_usage))

            conn.commit()

            usage_file = db_path.parent / self.storage_config.USAGE_FILE_NAME
            usage_file.write_text(str(total_usage))

            return inserted, errors
        except sqlite3.Error as e:
            self.display.print_error(f'LSNG write error: {e}')
            return 0, 0
        finally:
            conn.close()

    def _prepare_value(self, value_str):
        value_bytes = value_str.encode('utf-8', errors='surrogatepass')
        utf16_length = len(value_str)
        conversion_type = self.storage_config.CONVERSION_TYPE_UTF8

        if len(value_bytes) >= self.storage_config.COMPRESSION_THRESHOLD:
            compressed = self.snappy.compress(value_bytes)
            if compressed and len(compressed) < len(value_bytes):
                return (utf16_length, conversion_type, self.storage_config.COMPRESSION_SNAPPY, compressed)

        return (utf16_length, conversion_type, self.storage_config.COMPRESSION_NONE, value_bytes)

    def _dir_name_to_origin(self, dir_name):
        if self.storage_config.ORIGIN_SEPARATOR not in dir_name:
            return None
        parts = dir_name.split(self.storage_config.ORIGIN_SEPARATOR, 1)
        if len(parts) != 2:
            return None
        scheme = parts[0]
        host = parts[1]
        if not scheme or not host:
            return None
        return f'{scheme}://{host}'

    def delete_ls_entry(self, profile, origin, key):
        origin_dir_name = self.detector.make_origin_dir_name(origin)
        if origin_dir_name is None:
            return False

        data_db = (profile.path / 'storage' / 'default' / origin_dir_name /
                   self.storage_config.LS_DIR_NAME / self.storage_config.LS_DB_NAME)
        if not data_db.exists():
            return False

        conn = self._connect(data_db)
        if conn is None:
            return False
        try:
            cur = conn.cursor()
            cur.execute('DELETE FROM data WHERE key=?', (key,))
            conn.commit()
            return cur.rowcount > 0
        except sqlite3.Error as e:
            self.display.print_error(f'Could not delete LS entry: {e}')
            return False
        finally:
            conn.close()

    def add_ls_entry(self, profile, origin, key, value):
        origin_dir_name = self.detector.make_origin_dir_name(origin)
        if origin_dir_name is None:
            return False

        data_db = (profile.path / 'storage' / 'default' / origin_dir_name /
                   self.storage_config.LS_DIR_NAME / self.storage_config.LS_DB_NAME)
        data_db.parent.mkdir(parents=True, exist_ok=True)

        conn = self._connect(data_db)
        if conn is None:
            return False
        try:
            cur = conn.cursor()
            cur.execute('''CREATE TABLE IF NOT EXISTS database(
                origin TEXT NOT NULL,
                usage INTEGER NOT NULL DEFAULT 0,
                last_vacuum_time INTEGER NOT NULL DEFAULT 0,
                last_analyze_time INTEGER NOT NULL DEFAULT 0,
                last_vacuum_size INTEGER NOT NULL DEFAULT 0)''')
            cur.execute('''CREATE TABLE IF NOT EXISTS data(
                key TEXT PRIMARY KEY,
                utf16_length INTEGER NOT NULL,
                conversion_type INTEGER NOT NULL,
                compression_type INTEGER NOT NULL,
                last_access_time INTEGER NOT NULL DEFAULT 0,
                value BLOB NOT NULL)''')

            utf16_len, conv_type, comp_type, value_bytes = self._prepare_value(value)
            now_us = int(time.time() * 1_000_000)
            cur.execute('''INSERT OR REPLACE INTO data
                (key, utf16_length, conversion_type, compression_type, last_access_time, value)
                VALUES (?, ?, ?, ?, ?, ?)''',
                (key, utf16_len, conv_type, comp_type, now_us, value_bytes))
            conn.commit()
            self.display.print_success(f'Added LS entry: {origin} : {key}')
            return True
        except sqlite3.Error as e:
            self.display.print_error(f'Could not add LS entry: {e}')
            return False
        finally:
            conn.close()
