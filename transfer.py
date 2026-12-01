from config import AppConfig
from display import ConsoleDisplay, DisplayConfig
from brave import BraveBackend
from firefox import FirefoxBackend


class Transfer:

    def __init__(self, display=ConsoleDisplay(DisplayConfig), config=AppConfig):
        self.display = display
        self.config = config
        self.brave = BraveBackend(display)
        self.firefox = FirefoxBackend(display)

    def transfer_cookies(self, src_browser, src_profile, dst_browser, dst_profile, mode='merge'):
        if src_browser == 'Brave':
            cookies = self.brave.read_cookies(src_profile)
        else:
            cookies = self.firefox.read_cookies(src_profile)

        if not cookies:
            self.display.print_warning('No cookies to transfer')
            return 0

        if not self.display.confirm(f'Transfer {len(cookies)} cookies to {dst_profile.label()}?'):
            return 0

        if dst_browser == 'Firefox':
            return self.firefox.write_cookies(dst_profile, cookies, mode=mode)
        else:
            return self.brave.write_cookies(dst_profile, cookies)

    def transfer_storage(self, src_browser, src_profile, dst_browser, dst_profile, mode='replace'):
        if src_browser == 'Brave':
            storage = self.brave.read_storage(src_profile)
        else:
            storage = self.firefox.read_storage(src_profile)

        if not storage:
            self.display.print_warning('No LS to transfer')
            return 0

        total_keys = sum(len(v) for v in storage.values())
        if not self.display.confirm(f'Transfer {total_keys} LS keys ({len(storage)} origins) to {dst_profile.label()}?'):
            return 0

        if dst_browser == 'Firefox':
            return self.firefox.write_storage(dst_profile, storage, mode=mode)
        else:
            return self.brave.write_storage(dst_profile, storage)

    def transfer_all(self, src_browser, src_profile, dst_browser, dst_profile, mode='merge'):
        cookies_count = self.transfer_cookies(src_browser, src_profile, dst_browser, dst_profile, mode)
        ls_count = self.transfer_storage(src_browser, src_profile, dst_browser, dst_profile, 'replace')
        self.display.print_success(f'Transfer complete: {cookies_count} cookies, {ls_count} LS keys')
        return cookies_count + ls_count
