# Snack

> *🍪 Python toolkit that migrates cookies and Local Storage between Brave and Firefox with automatic profile detection 🔄*

![Python](https://img.shields.io/badge/Python-3776AB.svg?style=flat-square&logo=Python&logoColor=white)  ![SQLite](https://img.shields.io/badge/SQLite-003B57.svg?style=flat-square&logo=SQLite&logoColor=white)  ![colorama](https://img.shields.io/badge/colorama-F37726.svg?style=flat-square&logo=Python&logoColor=white)

## Overview

Snack is a Python toolkit for cross-browser cookie and Local Storage migration. It reads encrypted cookies from Brave via DPAPI decryption, parses Chromium's LevelDB Local Storage format with a pure-Python reader, and writes them into Firefox's LSNG storage layout — adapting dynamically to schema versions and Firefox forks. An interactive colored menu replaces CLI flags, with auto-detection of every browser profile on the system.

---

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Contributing](#contributing)
- [License](#license)

---

## Features

|      | Component         | Details                                                                                                                                                                                                                                          |
| :--- | :---------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ⚙️  | **Architecture**  | <ul><li>Interactive console application, no CLI flags — menu-driven via `colorama`</li><li>Modular backends: `BraveBackend` and `FirefoxBackend` behind a uniform interface</li><li>Pure-Python LevelDB + Snappy reader (no C++ compilation required)</li><li>Config injection through default parameters — no global state</li></ul> |
| 📄 | **Documentation** | <ul><li>No dedicated docs directory or wiki</li><li>This `README.md` is the sole documentation</li><li>`LICENSE` file present for legal terms</li></ul>                                                                                          |
| 🔌 | **Integrations**  | <ul><li>**rookiepy** — Brave cookie decryption through Windows DPAPI</li><li>**cramjam** — Rust-based Snappy compression for LSNG read/write</li><li>**psutil** — browser process detection for safety guards</li><li>**sqlite3** (stdlib) — direct access to `cookies.sqlite` and LSNG `data.sqlite`</li></ul> |
| 🧩 | **Modularity**    | <ul><li>One class per file: `App`, `ConsoleDisplay`, `SafetyGuard`, `ProfileDetector`, `LevelDB`, `BraveBackend`, `FirefoxBackend`, `Transfer`, `Importer`, `Exporter`</li><li>`Cookie` and `StorageEntry` data classes with `Validation` predicates</li><li>Backends share a uniform read/write interface — Chrome/Edge can be added by subclassing</li></ul> |
| ⚡️  | **Performance**   | <ul><li>Block-level LevelDB parser with Snappy decompression via Rust backend</li><li>Adaptive schema detection — single `PRAGMA user_version` check per database</li><li>No external server or daemon — direct file I/O</li></ul>                                                |
| 🛡️ | **Security**      | <ul><li>`SafetyGuard` enforces browser closure before any write</li><li>Automatic timestamped backups before destructive operations</li><li>Origin and key validation rejects malformed entries with null bytes or control characters</li><li>Writing to Brave is intentionally unsupported (DPAPI write complexity)</li></ul> |
| 📦 | **Dependencies**  | <ul><li>Core: **colorama**, **psutil**, **rookiepy**, **cramjam**</li><li>Package management via **pip**</li><li>stdlib only: `sqlite3`, `json`, `csv`, `pathlib`, `urllib.parse`</li></ul>                                                          |
| 🚀 | **Scalability**   | <ul><li>Single-user desktop tool — no distributed components</li><li>Handles 20k+ LS keys across 1000+ origins in seconds</li><li>Memory-bounded by LevelDB folder size, no streaming required</li></ul>                                                                          |

---

## Project Structure

```
└── Snack/
    ├── __main__.py
    ├── app.py
    ├── brave.py
    ├── config.py
    ├── detect.py
    ├── display.py
    ├── firefox.py
    ├── iokit.py
    ├── leveldb.py
    ├── model.py
    ├── safety.py
    ├── transfer.py
    ├── LICENSE
    ├── README.md
    └── requirements.txt
```

---

## Getting Started

### Prerequisites

- Python 3.10+
- Windows (DPAPI decryption requires Windows; Linux/macOS would need alternative cookie readers)

### Installation

```sh
git clone "https://github.com/IlluzyonistCode/Snack
cd Snack"
pip install -r requirements.txt
```

### Usage

```sh
python -m snack
```

---

## Contributing

- [Report Issues](https://github.com/IlluzyonistCode/Snack/issues)
- [Submit Pull Requests](https://github.com/IlluzyonistCode/Snack/pulls)
- [Discussions](https://github.com/IlluzyonistCode/Snack/discussions)

---

## License

Distributed under the [AGPL-3.0](LICENSE) license.
