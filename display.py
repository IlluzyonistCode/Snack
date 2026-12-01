from config import AppConfig, DisplayConfig


class ConsoleDisplay:

    def __init__(self, config=DisplayConfig):
        self.config = config

    def print_info(self, message):
        prefix = self.config.INFO_PREFIX
        symbol = self.config.SYMBOL_INFO
        color = self.config.CYAN
        reset = self.config.RESET
        print(f'{color}{prefix}{symbol}{message}{reset}')

    def print_success(self, message):
        prefix = self.config.SUCCESS_PREFIX
        symbol = self.config.SYMBOL_SUCCESS
        color = self.config.GREEN
        reset = self.config.RESET
        print(f'{color}{prefix}{symbol}{message}{reset}')

    def print_warning(self, message):
        prefix = self.config.WARNING_PREFIX
        symbol = self.config.SYMBOL_WARNING
        color = self.config.YELLOW
        reset = self.config.RESET
        print(f'{color}{prefix}{symbol}{message}{reset}')

    def print_error(self, message):
        prefix = self.config.ERROR_PREFIX
        symbol = self.config.SYMBOL_ERROR
        color = self.config.RED
        reset = self.config.RESET
        print(f'{color}{prefix}{symbol}{message}{reset}')

    def print_header(self, title):
        bold = self.config.BOLD
        cyan = self.config.CYAN
        reset = self.config.RESET
        width = self.config.MENU_WIDTH
        bar = self.config.SYMBOL_BOX_H * width
        print(f'\n{cyan}{bold}{bar}{reset}')
        print(f'{cyan}{bold}{title}{reset}')
        print(f'{cyan}{bold}{bar}{reset}')

    def print_section(self, title):
        bold = self.config.BOLD
        yellow = self.config.YELLOW
        reset = self.config.RESET
        print(f'\n{yellow}{bold}{title}{reset}')

    def print_menu(self, items):
        cyan = self.config.CYAN
        white = self.config.WHITE
        dim = self.config.DIM
        reset = self.config.RESET
        for label, description in items:
            print(f'  {cyan}[{label}]{reset} {white}{description}{reset}')

    def print_table(self, headers, rows):
        cyan = self.config.CYAN
        dim = self.config.DIM
        reset = self.config.RESET
        gap = self.config.TABLE_COLUMN_GAP

        col_widths = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                col_widths[i] = max(col_widths[i], len(str(cell)))

        header_line = gap.join(h.ljust(col_widths[i]) for i, h in enumerate(headers))
        print(f'{cyan}{header_line}{reset}')
        print(f'{dim}{"-" * len(header_line)}{reset}')
        for row in rows:
            line = gap.join(str(cell).ljust(col_widths[i]) for i, cell in enumerate(row))
            print(line)

    def print_kv(self, key, value):
        dim = self.config.DIM
        white = self.config.WHITE
        reset = self.config.RESET
        print(f'  {dim}{key}:{reset} {white}{value}{reset}')

    def print_browser_status(self, browsers):
        green = self.config.GREEN
        red = self.config.RED
        reset = self.config.RESET
        check = self.config.SYMBOL_CHECK
        cross = self.config.SYMBOL_CROSS
        for name, detected, detail in browsers:
            symbol = check if detected else cross
            color = green if detected else red
            print(f'  {color}{symbol} {name}{reset} {dim if not detected else ""}({detail}){reset}')

    def prompt(self, label, default=None):
        cyan = self.config.CYAN
        dim = self.config.DIM
        reset = self.config.RESET
        arrow = self.config.SYMBOL_ARROW
        prompt_sym = self.config.SYMBOL_PROMPT

        hint = f' {dim}[{default}]{reset}' if default is not None else ''
        try:
            value = input(f'{cyan}{prompt_sym} {label}{hint} {arrow} {reset}')
        except EOFError:
            return default if default is not None else ''
        if not value and default is not None:
            return default
        return value

    def prompt_choice(self, label, options):
        cyan = self.config.CYAN
        dim = self.config.DIM
        white = self.config.WHITE
        reset = self.config.RESET
        arrow = self.config.SYMBOL_ARROW
        prompt_sym = self.config.SYMBOL_PROMPT

        for i, opt in enumerate(options, 1):
            print(f'  {dim}[{i}]{reset} {white}{opt}{reset}')

        while True:
            try:
                raw = input(f'{cyan}{prompt_sym} {label} {arrow} {reset}')
            except EOFError:
                return None
            try:
                idx = int(raw)
                if 1 <= idx <= len(options):
                    return idx - 1
            except ValueError:
                pass
            self.print_warning('Invalid choice, try again')

    def confirm(self, message, default=False):
        yellow = self.config.YELLOW
        dim = self.config.DIM
        reset = self.config.RESET
        arrow = self.config.SYMBOL_ARROW
        prompt_sym = self.config.SYMBOL_PROMPT
        hint = 'Y/n' if default else 'y/N'

        try:
            raw = input(f'{yellow}{prompt_sym} {message} [{hint}] {arrow} {reset}').strip().lower()
        except EOFError:
            return default
        if not raw:
            return default
        return raw in ('y', 'yes')

    def pause(self):
        dim = self.config.DIM
        reset = self.config.RESET
        try:
            input(f'{dim}Press Enter to continue...{reset}')
        except EOFError:
            pass

    def print_progress(self, current, total, label):
        dim = self.config.DIM
        cyan = self.config.CYAN
        reset = self.config.RESET
        pct = int(100 * current / total) if total else 100
        bar_len = 20
        filled = int(bar_len * current / total) if total else bar_len
        bar = '█' * filled + '░' * (bar_len - filled)
        print(f'\r{dim}{label}: {reset}{cyan}{bar}{reset} {pct}% ({current}/{total})', end='', flush=True)
        if current >= total:
            print()

    def clear_screen(self):
        import os as _os
        _os.system('cls' if _os.name == 'nt' else 'clear')
