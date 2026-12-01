import csv
import json
from pathlib import Path

from config import AppConfig
from display import ConsoleDisplay, DisplayConfig
from model import Cookie, StorageEntry


class Exporter:

    def __init__(self, display=ConsoleDisplay(DisplayConfig), config=AppConfig):
        self.display = display
        self.config = config

    def export_json(self, cookies, storage, output_path):
        data = {
            'cookies': [c.to_dict() for c in cookies],
            'storage': {
                origin: [
                    StorageEntry(origin=origin, key=k, value=v).to_dict()
                    for k, v in items.items()
                ]
                for origin, items in storage.items()
            }
        }
        try:
            Path(output_path).write_text(
                json.dumps(data, indent=self.config.JSON_INDENT,
                          ensure_ascii=self.config.JSON_ENSURE_ASCII),
                encoding=self.config.ENCODING)
            self.display.print_success(f'Exported to {output_path}')
            return True
        except Exception as e:
            self.display.print_error(f'Could not export: {e}')
            return False

    def export_netscape(self, cookies, output_path):
        lines = ['# Netscape HTTP Cookie File', '# This is a generated file! Do not edit.', '']
        for c in cookies:
            domain = c.host
            flag = 'TRUE' if c.domain_has_dot() else 'FALSE'
            path = c.path
            secure = 'TRUE' if c.is_secure else 'FALSE'
            expiry = str(c.expiry) if c.expiry > 0 else '0'
            lines.append('\t'.join([domain, flag, path, secure, expiry, c.name, c.value]))

        try:
            Path(output_path).write_text('\n'.join(lines), encoding=self.config.ENCODING)
            self.display.print_success(f'Exported {len(cookies)} cookies to {output_path}')
            return True
        except Exception as e:
            self.display.print_error(f'Could not export: {e}')
            return False

    def export_csv(self, cookies, output_path):
        try:
            with open(output_path, 'w', newline='', encoding=self.config.ENCODING) as f:
                writer = csv.writer(f)
                writer.writerow(['host', 'name', 'value', 'path', 'expiry', 'secure', 'httpOnly', 'sameSite'])
                for c in cookies:
                    writer.writerow([c.host, c.name, c.value, c.path, c.expiry,
                                     c.is_secure, c.is_http_only, c.same_site])
            self.display.print_success(f'Exported {len(cookies)} cookies to {output_path}')
            return True
        except Exception as e:
            self.display.print_error(f'Could not export: {e}')
            return False


class Importer:

    def __init__(self, display=ConsoleDisplay(DisplayConfig), config=AppConfig):
        self.display = display
        self.config = config

    def import_json(self, input_path):
        try:
            data = json.loads(Path(input_path).read_text(encoding=self.config.ENCODING))
        except Exception as e:
            self.display.print_error(f'Could not read JSON: {e}')
            return [], {}

        cookies = [Cookie.from_dict(c) for c in data.get('cookies', [])]
        storage = {}
        for origin, entries in data.get('storage', {}).items():
            storage[origin] = {}
            for entry in entries:
                e = StorageEntry.from_dict(entry)
                storage[origin][e.key] = e.value

        self.display.print_success(f'Imported {len(cookies)} cookies, {sum(len(v) for v in storage.values())} LS keys')
        return cookies, storage

    def import_netscape(self, input_path):
        cookies = []
        try:
            lines = Path(input_path).read_text(encoding=self.config.ENCODING).splitlines()
        except Exception as e:
            self.display.print_error(f'Could not read file: {e}')
            return []

        for line in lines:
            if not line or line.startswith('#'):
                continue
            parts = line.split('\t')
            if len(parts) < 7:
                continue
            domain = parts[0]
            host = domain if domain.startswith('.') else domain
            path = parts[2]
            secure = 1 if parts[3] == 'TRUE' else 0
            try:
                expiry = int(parts[4])
            except ValueError:
                expiry = 0
            name = parts[5]
            value = parts[6]
            cookies.append(Cookie(
                name=name, value=value, host=host, path=path,
                expiry=expiry, is_secure=secure, same_site=1, scheme_map=3
            ))

        self.display.print_success(f'Imported {len(cookies)} cookies from Netscape format')
        return cookies

    def import_csv(self, input_path):
        cookies = []
        try:
            with open(input_path, 'r', encoding=self.config.ENCODING) as f:
                reader = csv.DictReader(f)
                for row in reader:
                    try:
                        expiry = int(row.get('expiry', 0))
                    except ValueError:
                        expiry = 0
                    cookies.append(Cookie(
                        name=row.get('name', ''),
                        value=row.get('value', ''),
                        host=row.get('host', ''),
                        path=row.get('path', '/'),
                        expiry=expiry,
                        is_secure=int(row.get('secure', 0)),
                        is_http_only=int(row.get('httpOnly', 0)),
                        same_site=int(row.get('sameSite', 1)),
                        scheme_map=3,
                    ))
        except Exception as e:
            self.display.print_error(f'Could not read CSV: {e}')
            return []

        self.display.print_success(f'Imported {len(cookies)} cookies from CSV')
        return cookies
