import json
import os
from pathlib import Path
from urllib.parse import urlparse

from config import AppConfig, BrowserConfig
from display import ConsoleDisplay, DisplayConfig


class Profile:

    def __init__(self, browser, folder, display_name, path):
        self.browser = browser
        self.folder = folder
        self.display_name = display_name
        self.path = path

    def label(self):
        return f'{self.browser}:{self.display_name}'

    def __repr__(self):
        return f'Profile({self.browser}:{self.display_name})'


class ProfileDetector:

    def __init__(self, display=ConsoleDisplay(DisplayConfig), config=AppConfig, browser_config=BrowserConfig):
        self.display = display
        self.config = config
        self.browser_config = browser_config
        self.localappdata = Path(os.environ.get(
            self.browser_config.LOCALAPPDATA_ENV,
            Path.home() / 'AppData' / 'Local'))
        self.appdata = Path(os.environ.get(
            self.browser_config.APPDATA_ENV,
            Path.home() / 'AppData' / 'Roaming'))

    def find_brave_user_data(self):
        return (self.localappdata /
                self.browser_config.BRAVE_VENDOR_DIR /
                self.browser_config.BRAVE_PRODUCT_DIR /
                self.browser_config.BRAVE_USER_DATA_DIR)

    def find_firefox_profiles_dir(self):
        return (self.appdata /
                self.browser_config.FIREFOX_VENDOR_DIR /
                self.browser_config.FIREFOX_PRODUCT_DIR /
                self.browser_config.FIREFOX_PROFILES_DIR)

    def detect_brave(self):
        user_data = self.find_brave_user_data()
        if not user_data.exists():
            return []
        local_state = user_data / self.browser_config.BRAVE_LOCAL_STATE_FILE
        if not local_state.exists():
            return self._detect_brave_by_folders(user_data)

        try:
            data = json.loads(local_state.read_text(encoding=self.config.ENCODING))
            info_cache = data.get('profile', {}).get('info_cache', {})
            profiles = []
            for folder, info in info_cache.items():
                display_name = info.get('name', folder)
                full_path = user_data / folder
                if full_path.exists():
                    profiles.append(Profile('Brave', folder, display_name, full_path))
            return profiles
        except (json.JSONDecodeError, KeyError):
            return self._detect_brave_by_folders(user_data)

    def _detect_brave_by_folders(self, user_data):
        profiles = []
        for folder in self.browser_config.CHROMIUM_PROFILE_FOLDERS:
            full_path = user_data / folder
            if full_path.exists():
                profiles.append(Profile('Brave', folder, folder, full_path))
        return profiles

    def _parse_firefox_profiles_ini(self):
        ini_path = (self.appdata /
                    self.browser_config.FIREFOX_VENDOR_DIR /
                    self.browser_config.FIREFOX_PRODUCT_DIR /
                    self.browser_config.FIREFOX_PROFILES_INI)
        if not ini_path.exists():
            return {}, {}

        name_map = {}
        defaults = {}
        current_section = None
        current_name = None
        current_path = None

        for line in ini_path.read_text(encoding=self.config.ENCODING).splitlines():
            line = line.strip()
            if not line or line.startswith('#') or line.startswith(';'):
                continue
            if line.startswith('[') and line.endswith(']'):
                if current_path and current_name:
                    name_map[current_path] = current_name
                current_section = line[1:-1]
                current_name = None
                current_path = None
                continue
            if '=' in line:
                key, val = line.split('=', 1)
                key = key.strip()
                val = val.strip()
                if key == 'Name':
                    current_name = val
                elif key == 'Path':
                    if val.startswith('Profiles/'):
                        current_path = val.split('/')[-1]
                elif key == 'Default' and current_section and current_section.startswith('Install'):
                    if val.startswith('Profiles/'):
                        defaults[current_section] = val.split('/')[-1]

        if current_path and current_name:
            name_map[current_path] = current_name
        return name_map, defaults

    def detect_firefox(self):
        profiles_dir = self.find_firefox_profiles_dir()
        if not profiles_dir.exists():
            return []

        name_map, defaults = self._parse_firefox_profiles_ini()
        profiles = []
        for p in sorted(profiles_dir.iterdir()):
            if not p.is_dir():
                continue
            name = name_map.get(p.name, p.name)
            profiles.append(Profile('Firefox', p.name, name, p))
        return profiles

    def find_active_firefox_profile(self):
        profiles = self.detect_firefox()
        if not profiles:
            return None
        _, defaults = self._parse_firefox_profiles_ini()
        if defaults:
            for section_path in defaults.values():
                for p in profiles:
                    if p.folder == section_path:
                        cookies_db = p.path / 'cookies.sqlite'
                        if cookies_db.exists():
                            return p
        for p in profiles:
            cookies_db = p.path / 'cookies.sqlite'
            if cookies_db.exists():
                return p
        return profiles[0] if profiles else None

    def detect_all(self):
        brave = self.detect_brave()
        firefox = self.detect_firefox()
        return {'Brave': brave, 'Firefox': firefox}

    def print_detection(self):
        all_profiles = self.detect_all()
        self.display.print_section('Detected browsers')
        browsers_status = []
        for browser, profiles in all_profiles.items():
            if profiles:
                names = ', '.join(p.display_name for p in profiles)
                detail = f'{len(profiles)} profiles: {names}'
                browsers_status.append((browser, True, detail))
            else:
                browsers_status.append((browser, False, 'not found'))
        self.display.print_browser_status(browsers_status)
        return all_profiles

    def select_profile(self, browser_name, profiles):
        if not profiles:
            self.display.print_error(f'No {browser_name} profiles found')
            return None
        if len(profiles) == 1:
            return profiles[0]
        options = [p.label() for p in profiles]
        idx = self.display.prompt_choice(f'Select {browser_name} profile', options)
        if idx is None:
            return None
        return profiles[idx]

    def make_origin_dir_name(self, origin):
        if not origin or '\x00' in origin or '\x01' in origin:
            return None
        parsed = urlparse(origin)
        scheme = parsed.scheme or 'https'
        host = parsed.hostname or ''
        if not host or '\x00' in host or '\x01' in host:
            return None
        for bad_char in ('<', '>', '"', '|', '?', '*'):
            host = host.replace(bad_char, '_')
        port = parsed.port
        if port and port not in (80, 443):
            return f'{scheme}{self._separator()}{host}:{port}'
        return f'{scheme}{self._separator()}{host}'

    def _separator(self):
        from config import StorageConfig
        return StorageConfig.ORIGIN_SEPARATOR
