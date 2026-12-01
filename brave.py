from pathlib import Path
from collections import defaultdict

from config import AppConfig, BrowserConfig, CookieConfig, StorageConfig
from detect import ProfileDetector, Profile
from display import ConsoleDisplay, DisplayConfig
from leveldb import LevelDB
from model import Cookie, StorageEntry, Validation


class BraveBackend:

    def __init__(self, display=ConsoleDisplay(DisplayConfig), config=AppConfig,
                 browser_config=BrowserConfig, storage_config=StorageConfig):
        self.display = display
        self.config = config
        self.browser_config = browser_config
        self.storage_config = storage_config
        self.detector = ProfileDetector(display, config, browser_config)
        self.leveldb = LevelDB(display, storage_config)
        self.validation = Validation()
        self._rookiepy = None

    def load_rookiepy(self):
        if self._rookiepy is not None:
            return self._rookiepy
        try:
            import rookiepy
            self._rookiepy = rookiepy
            return rookiepy
        except ImportError:
            self.display.print_error('rookiepy is not installed. Run: pip install rookiepy')
            return None

    def find_profiles(self):
        return self.detector.detect_brave()

    def find_cookies_path(self, profile_path):
        candidates = [
            profile_path / 'Network' / 'Cookies',
            profile_path / 'Cookies',
        ]
        for c in candidates:
            if c.exists():
                return c
        return None

    def read_cookies(self, profile, domain_filter=None):
        rookiepy = self.load_rookiepy()
        if rookiepy is None:
            return []

        cookies_path = self.find_cookies_path(profile.path)
        if cookies_path is None:
            self.display.print_error(f'Cookies file not found in {profile.label()}')
            return []

        try:
            raw = rookiepy.chrome(str(cookies_path))
        except Exception as e:
            self.display.print_error(f'Could not read Brave cookies: {e}')
            try:
                raw = rookiepy.brave(domains=[])
            except Exception as e2:
                self.display.print_error(f'Fallback failed: {e2}')
                return []

        cookies = []
        for c in raw:
            domain = c.get('domain', '')
            if domain_filter and domain_filter != '*':
                if domain_filter.lstrip('.') not in domain:
                    continue
            cookie = Cookie.from_rookiepy(c, self.config)
            cookies.append(cookie)

        self.display.print_success(f'Read {len(cookies)} cookies from {profile.label()}')
        return cookies

    def read_storage(self, profile, origin_filter=None):
        ls_path = profile.path / 'Local Storage' / 'leveldb'
        if not ls_path.exists():
            self.display.print_warning(f'No Local Storage in {profile.label()}')
            return {}

        raw_entries = self.leveldb.read_folder(ls_path)
        self.display.print_info(f'Read {len(raw_entries)} LevelDB records')

        storage = defaultdict(dict)
        meta_count = 0
        skipped_count = 0

        for key_bytes, value_bytes in raw_entries.items():
            parsed = self.leveldb.parse_ls_key(key_bytes, self.storage_config)
            if parsed is None:
                if key_bytes.startswith(b'META:') or key_bytes.startswith(b'METAACCESS:'):
                    meta_count += 1
                else:
                    skipped_count += 1
                continue

            origin, ls_key, scheme, host = parsed
            if origin_filter and origin_filter != '*':
                if origin_filter not in origin:
                    continue

            if not self.validation.is_valid_ls_key(ls_key):
                skipped_count += 1
                continue

            value_str = self.leveldb.parse_ls_value(value_bytes, self.storage_config)
            storage[origin][ls_key] = value_str

        total_keys = sum(len(v) for v in storage.values())
        self.display.print_info(f'META: {meta_count} | Skipped: {skipped_count}')
        self.display.print_success(f'Parsed {total_keys} LS keys for {len(storage)} origins')

        return dict(storage)

    def write_cookies(self, profile, cookies):
        self.display.print_warning('Writing cookies to Brave is not supported (DPAPI encryption)')
        self.display.print_info('Use the Import/Export functions instead')
        return False

    def write_storage(self, profile, storage_data):
        self.display.print_warning('Writing LS to Brave is not supported (LevelDB write required)')
        self.display.print_info('Use the Import/Export functions instead')
        return False
