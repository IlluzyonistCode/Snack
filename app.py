from config import AppConfig, BrowserConfig, DisplayConfig
from detect import ProfileDetector
from display import ConsoleDisplay
from safety import SafetyGuard
from brave import BraveBackend
from firefox import FirefoxBackend
from transfer import Transfer
from iokit import Importer, Exporter
from model import Cookie, StorageEntry, Validation


class App:

    def __init__(self, config=AppConfig, browser_config=BrowserConfig, display_config=DisplayConfig):
        self.config = config
        self.browser_config = browser_config
        self.display = ConsoleDisplay(display_config)
        self.guard = SafetyGuard(self.display)
        self.detector = ProfileDetector(self.display)
        self.brave = BraveBackend(self.display)
        self.firefox = FirefoxBackend(self.display)
        self.transfer = Transfer(self.display)
        self.importer = Importer(self.display)
        self.exporter = Exporter(self.display)
        self.validation = Validation()
        self.profiles = {'Brave': [], 'Firefox': []}

    def run(self):
        self.display.clear_screen()
        self.display.print_header(f'{self.config.APP_NAME} v{self.config.APP_VERSION}')
        self.display.print_info('Cookie & Local Storage Toolkit')
        self.refresh_detection()

        while True:
            self.show_menu()
            choice = self.display.prompt('Choice', default='0')
            if choice == '0':
                self.display.print_info('Goodbye!')
                break
            self.handle_choice(choice)

    def refresh_detection(self):
        self.profiles = self.detector.detect_all()
        self.detector.print_detection()

    def show_menu(self):
        self.display.print_section('View & Edit')
        self.display.print_menu([
            ('1', 'View cookies'),
            ('2', 'View local storage'),
            ('3', 'Add cookie'),
            ('4', 'Add local storage entry'),
            ('5', 'Delete cookie'),
            ('6', 'Delete local storage entry'),
        ])

        self.display.print_section('Transfer')
        self.display.print_menu([
            ('9', 'Brave -> Firefox'),
            ('10', 'Firefox -> Brave'),
            ('11', 'Profile -> Profile (same browser)'),
        ])

        self.display.print_section('Import / Export')
        self.display.print_menu([
            ('12', 'Import from JSON'),
            ('13', 'Import from cookies.txt (Netscape)'),
            ('14', 'Export to JSON'),
            ('15', 'Export to cookies.txt'),
            ('16', 'Export to CSV'),
        ])

        self.display.print_section('Utils')
        self.display.print_menu([
            ('17', 'Detect browsers & profiles'),
            ('18', 'Clean backups'),
        ])

    def handle_choice(self, choice):
        actions = {
            '1': self.view_cookies,
            '2': self.view_storage,
            '3': self.add_cookie,
            '4': self.add_ls_entry,
            '5': self.delete_cookie,
            '6': self.delete_ls_entry,
            '9': lambda: self.transfer_data('Brave', 'Firefox'),
            '10': lambda: self.transfer_data('Firefox', 'Brave'),
            '11': self.transfer_same_browser,
            '12': self.import_json,
            '13': self.import_netscape,
            '14': self.export_json,
            '15': self.export_netscape,
            '16': self.export_csv,
            '17': self.refresh_detection,
            '18': self.clean_backups,
        }
        action = actions.get(choice)
        if action:
            try:
                action()
            except KeyboardInterrupt:
                self.display.print_warning('Cancelled')
            except Exception as e:
                self.display.print_error(f'Unexpected error: {e}')
            self.display.pause()
        else:
            self.display.print_warning('Invalid choice')

    def select_browser_and_profile(self):
        browsers = []
        if self.profiles.get('Brave'):
            browsers.append('Brave')
        if self.profiles.get('Firefox'):
            browsers.append('Firefox')
        if not browsers:
            self.display.print_error('No browsers detected')
            return None, None
        idx = self.display.prompt_choice('Select browser', browsers)
        if idx is None:
            return None, None
        browser = browsers[idx]
        profiles = self.profiles[browser]
        profile = self.detector.select_profile(browser, profiles)
        return browser, profile

    def view_cookies(self):
        browser, profile = self.select_browser_and_profile()
        if profile is None:
            return
        domain = self.display.prompt('Domain filter (* for all)', default='*')
        if browser == 'Brave':
            cookies = self.brave.read_cookies(profile, domain)
        else:
            cookies = self.firefox.read_cookies(profile, domain)
        if not cookies:
            self.display.print_warning('No cookies found')
            return
        headers = ['Host', 'Name', 'Path', 'Secure', 'HttpOnly', 'Expiry']
        rows = []
        for c in cookies[:50]:
            rows.append([c.host[:30], c.name[:30], c.path, c.is_secure, c.is_http_only, c.expiry])
        self.display.print_table(headers, rows)
        if len(cookies) > 50:
            self.display.print_info(f'Showing first 50 of {len(cookies)} cookies')

    def view_storage(self):
        browser, profile = self.select_browser_and_profile()
        if profile is None:
            return
        origin = self.display.prompt('Origin filter (* for all)', default='*')
        if browser == 'Brave':
            storage = self.brave.read_storage(profile, origin)
        else:
            storage = self.firefox.read_storage(profile, origin)
        if not storage:
            self.display.print_warning('No local storage found')
            return
        headers = ['Origin', 'Key', 'Value (preview)']
        rows = []
        shown = 0
        for org, items in storage.items():
            for k, v in items.items():
                preview = (v[:50] + '...') if len(v) > 50 else v
                rows.append([org[:35], k[:30], preview])
                shown += 1
                if shown >= 50:
                    break
            if shown >= 50:
                break
        self.display.print_table(headers, rows)
        total = sum(len(v) for v in storage.values())
        self.display.print_info(f'Showing first 50 of {total} keys across {len(storage)} origins')

    def add_cookie(self):
        browser, profile = self.select_browser_and_profile()
        if profile is None:
            return
        if browser != 'Firefox':
            self.display.print_warning('Adding cookies is only supported for Firefox')
            return
        if not self.guard.ensure_browsers_closed():
            return
        host = self.display.prompt('Host (e.g. .example.com)')
        if not host:
            return
        name = self.display.prompt('Name')
        value = self.display.prompt('Value')
        path = self.display.prompt('Path', default='/')
        expiry_str = self.display.prompt('Expiry (epoch seconds, 0=session)', default='0')
        try:
            expiry = int(expiry_str)
        except ValueError:
            expiry = 0
        cookie = Cookie(name=name, value=value, host=host, path=path,
                       expiry=expiry, same_site=1, scheme_map=3)
        self.firefox.add_cookie(profile, cookie)

    def add_ls_entry(self):
        browser, profile = self.select_browser_and_profile()
        if profile is None:
            return
        if browser != 'Firefox':
            self.display.print_warning('Adding LS is only supported for Firefox')
            return
        if not self.guard.ensure_browsers_closed():
            return
        origin = self.display.prompt('Origin (e.g. https://example.com)')
        if not origin:
            return
        key = self.display.prompt('Key')
        value = self.display.prompt('Value')
        self.firefox.add_ls_entry(profile, origin, key, value)

    def delete_cookie(self):
        browser, profile = self.select_browser_and_profile()
        if profile is None:
            return
        if browser != 'Firefox':
            self.display.print_warning('Deleting cookies is only supported for Firefox')
            return
        if not self.guard.ensure_browsers_closed():
            return
        host = self.display.prompt('Host')
        name = self.display.prompt('Name')
        path = self.display.prompt('Path', default='/')
        if self.display.confirm(f'Delete cookie {host} : {name}?'):
            self.firefox.delete_cookie(profile, host, name, path)

    def delete_ls_entry(self):
        browser, profile = self.select_browser_and_profile()
        if profile is None:
            return
        if browser != 'Firefox':
            self.display.print_warning('Deleting LS is only supported for Firefox')
            return
        if not self.guard.ensure_browsers_closed():
            return
        origin = self.display.prompt('Origin')
        key = self.display.prompt('Key')
        if self.display.confirm(f'Delete LS entry {origin} : {key}?'):
            self.firefox.delete_ls_entry(profile, origin, key)

    def transfer_data(self, src_browser, dst_browser):
        src_profiles = self.profiles.get(src_browser, [])
        dst_profiles = self.profiles.get(dst_browser, [])
        if not src_profiles:
            self.display.print_error(f'No {src_browser} profiles found')
            return
        if not dst_profiles:
            self.display.print_error(f'No {dst_browser} profiles found')
            return

        src_profile = self.detector.select_profile(src_browser, src_profiles)
        if src_profile is None:
            return
        dst_profile = self.detector.select_profile(dst_browser, dst_profiles)
        if dst_profile is None:
            return

        what = self.display.prompt_choice('What to transfer', ['Cookies', 'Local Storage', 'Both'])
        mode_idx = self.display.prompt_choice('Mode', ['Merge', 'Replace'])
        mode = 'merge' if mode_idx == 0 else 'replace'

        if not self.guard.ensure_browsers_closed():
            return

        if what == 0:
            self.transfer.transfer_cookies(src_browser, src_profile, dst_browser, dst_profile, mode)
        elif what == 1:
            self.transfer.transfer_storage(src_browser, src_profile, dst_browser, dst_profile, 'replace')
        else:
            self.transfer.transfer_all(src_browser, src_profile, dst_browser, dst_profile, mode)

    def transfer_same_browser(self):
        browsers = []
        if self.profiles.get('Brave') and len(self.profiles['Brave']) > 1:
            browsers.append('Brave')
        if self.profiles.get('Firefox') and len(self.profiles['Firefox']) > 1:
            browsers.append('Firefox')
        if not browsers:
            self.display.print_warning('No browser with multiple profiles found')
            return
        idx = self.display.prompt_choice('Select browser', browsers)
        if idx is None:
            return
        browser = browsers[idx]
        profiles = self.profiles[browser]
        self.display.print_info('Select source profile')
        src = self.detector.select_profile(browser, profiles)
        if src is None:
            return
        self.display.print_info('Select destination profile')
        dst = self.detector.select_profile(browser, profiles)
        if dst is None or dst == src:
            self.display.print_warning('Invalid destination')
            return
        if not self.guard.ensure_browsers_closed():
            return
        what = self.display.prompt_choice('What to transfer', ['Cookies', 'Local Storage', 'Both'])
        if what == 0:
            self.transfer.transfer_cookies(browser, src, browser, dst, 'merge')
        elif what == 1:
            self.transfer.transfer_storage(browser, src, browser, dst, 'replace')
        else:
            self.transfer.transfer_all(browser, src, browser, dst, 'merge')

    def import_json(self):
        path = self.display.prompt('JSON file path')
        if not path:
            return
        cookies, storage = self.importer.import_json(path)
        if not cookies and not storage:
            return
        browser, profile = self.select_browser_and_profile()
        if profile is None:
            return
        if browser != 'Firefox':
            self.display.print_warning('Importing to Brave is not supported')
            return
        if not self.guard.ensure_browsers_closed():
            return
        if cookies:
            self.firefox.write_cookies(profile, cookies, 'merge')
        if storage:
            self.firefox.write_storage(profile, storage, 'replace')

    def import_netscape(self):
        path = self.display.prompt('cookies.txt file path')
        if not path:
            return
        cookies = self.importer.import_netscape(path)
        if not cookies:
            return
        browser, profile = self.select_browser_and_profile()
        if profile is None:
            return
        if browser != 'Firefox':
            self.display.print_warning('Importing to Brave is not supported')
            return
        if not self.guard.ensure_browsers_closed():
            return
        self.firefox.write_cookies(profile, cookies, 'merge')

    def export_json(self):
        browser, profile = self.select_browser_and_profile()
        if profile is None:
            return
        if browser == 'Brave':
            cookies = self.brave.read_cookies(profile)
            storage = self.brave.read_storage(profile)
        else:
            cookies = self.firefox.read_cookies(profile)
            storage = self.firefox.read_storage(profile)
        path = self.display.prompt('Output JSON path', default='export.json')
        self.exporter.export_json(cookies, storage, path)

    def export_netscape(self):
        browser, profile = self.select_browser_and_profile()
        if profile is None:
            return
        if browser == 'Brave':
            cookies = self.brave.read_cookies(profile)
        else:
            cookies = self.firefox.read_cookies(profile)
        if not cookies:
            self.display.print_warning('No cookies to export')
            return
        path = self.display.prompt('Output file path', default='cookies.txt')
        self.exporter.export_netscape(cookies, path)

    def export_csv(self):
        browser, profile = self.select_browser_and_profile()
        if profile is None:
            return
        if browser == 'Brave':
            cookies = self.brave.read_cookies(profile)
        else:
            cookies = self.firefox.read_cookies(profile)
        if not cookies:
            self.display.print_warning('No cookies to export')
            return
        path = self.display.prompt('Output CSV path', default='cookies.csv')
        self.exporter.export_csv(cookies, path)

    def clean_backups(self):
        import glob
        base = self.detector.find_firefox_profiles_dir()
        if not base.exists():
            self.display.print_warning('No Firefox profiles directory found')
            return
        backups = list(base.rglob('*backup_*'))
        if not backups:
            self.display.print_info('No backup files found')
            return
        self.display.print_info(f'Found {len(backups)} backup files')
        for b in backups[:10]:
            self.display.print_kv(b.name, f'{b.stat().st_size:,} bytes')
        if len(backups) > 10:
            self.display.print_info(f'...and {len(backups) - 10} more')
        if self.display.confirm(f'Delete all {len(backups)} backup files?'):
            deleted = 0
            for b in backups:
                try:
                    b.unlink()
                    deleted += 1
                except OSError:
                    pass
            self.display.print_success(f'Deleted {deleted} backup files')
