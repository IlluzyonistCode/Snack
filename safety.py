import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

import psutil

from config import AppConfig, BrowserConfig
from display import ConsoleDisplay, DisplayConfig


class SafetyGuard:

    def __init__(self, display=ConsoleDisplay(DisplayConfig), config=AppConfig, browser_config=BrowserConfig):
        self.display = display
        self.config = config
        self.browser_config = browser_config

    def is_process_running(self, names):
        name_lower_set = frozenset(n.lower() for n in names)
        for proc in psutil.process_iter(['name']):
            try:
                proc_name = proc.info['name']
                if proc_name and proc_name.lower() in name_lower_set:
                    return True
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return False

    def find_running_browsers(self):
        running = []
        names = self.browser_config.ALL_PROCESS_NAMES
        name_lower_set = frozenset(n.lower() for n in names)
        for proc in psutil.process_iter(['name']):
            try:
                proc_name = proc.info['name']
                if proc_name and proc_name.lower() in name_lower_set:
                    running.append(proc_name)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return list(set(running))

    def ensure_browsers_closed(self):
        running = self.find_running_browsers()
        if running:
            self.display.print_error(f'Browsers are running: {set(running)}')
            self.display.print_warning('Close them completely via Task Manager and try again')
            return False
        return True

    def ensure_browsers_closed_or_abort(self):
        if not self.ensure_browsers_closed():
            return False
        return True

    def create_backup(self, db_path):
        timestamp = datetime.now().strftime(self.config.BACKUP_TIMESTAMP_FORMAT)
        backup_path = db_path.with_suffix(db_path.suffix + self.config.BACKUP_SUFFIX + '_' + timestamp)
        try:
            shutil.copy2(db_path, backup_path)
            self.display.print_success(f'Backup created: {backup_path.name}')
            return backup_path
        except Exception as e:
            self.display.print_error(f'Could not create backup: {e}')
            return None

    def restore_backup(self, backup_path, target_path):
        try:
            shutil.copy2(backup_path, target_path)
            self.display.print_success(f'Restored from: {backup_path.name}')
            return True
        except Exception as e:
            self.display.print_error(f'Could not restore: {e}')
            return False

    def confirm_destructive(self, message):
        return self.display.confirm(message, default=False)

    def validate_database(self, db_path):
        if not db_path.exists():
            self.display.print_error(f'File not found: {db_path}')
            return False
        try:
            conn = sqlite3.connect(str(db_path))
            conn.execute('SELECT 1')
            conn.close()
            return True
        except sqlite3.Error as e:
            self.display.print_error(f'Database is corrupted: {e}')
            return False

    def clean_wal_files(self, db_path):
        for ext in ['-wal', '-shm']:
            sidecar = db_path.with_name(db_path.stem + ext)
            if sidecar.exists():
                try:
                    sidecar.unlink()
                except OSError:
                    pass
