import struct
from pathlib import Path

from config import StorageConfig
from display import ConsoleDisplay, DisplayConfig


class Snappy:

    def __init__(self, display=ConsoleDisplay(DisplayConfig)):
        self.display = display
        try:
            import cramjam
            self.cramjam = cramjam
            self.available = True
        except ImportError:
            self.cramjam = None
            self.available = False

    def decompress(self, data, config=StorageConfig):
        if not data:
            return b''
        if not self.available:
            return _decompress_pure_python(data)
        for method_name in ('decompress_raw', 'decompress'):
            method = getattr(self.cramjam.snappy, method_name, None)
            if method is None:
                continue
            try:
                result = method(data)
                if hasattr(result, 'tobytes'):
                    return bytes(result.tobytes())
                elif hasattr(result, 'read'):
                    return result.read()
                else:
                    return bytes(result)
            except Exception:
                continue
        return _decompress_pure_python(data)

    def compress(self, data, config=StorageConfig):
        if not data or not self.available:
            return None
        for method_name in ('compress_raw', 'compress'):
            method = getattr(self.cramjam.snappy, method_name, None)
            if method is None:
                continue
            try:
                result = method(data)
                if hasattr(result, 'tobytes'):
                    return bytes(result.tobytes())
                elif hasattr(result, 'read'):
                    return result.read()
                else:
                    return bytes(result)
            except Exception:
                continue
        return None


def _read_varint(data, offset):
    result = 0
    shift = 0
    while offset < len(data):
        b = data[offset]
        offset += 1
        result |= (b & 0x7F) << shift
        if (b & 0x80) == 0:
            return result, offset
        shift += 7
        if shift >= 64:
            break
    return result, offset


def _decompress_pure_python(data, config=StorageConfig):
    if not data:
        return b''

    uncompressed_len = 0
    shift = 0
    offset = 0
    while offset < len(data):
        b = data[offset]
        offset += 1
        uncompressed_len |= (b & 0x7F) << shift
        if (b & 0x80) == 0:
            break
        shift += 7
        if shift >= 64:
            return b''

    if uncompressed_len == 0 or uncompressed_len > 200 * 1024 * 1024:
        return b''

    result = bytearray(uncompressed_len)
    pos = 0

    while offset < len(data) and pos < uncompressed_len:
        tag = data[offset]
        offset += 1
        tag_type = tag & 0x03

        if tag_type == 0:
            code = tag >> 2
            if code < 60:
                literal_len = code + 1
            elif code == 60:
                if offset + 1 > len(data):
                    break
                literal_len = data[offset] + 1
                offset += 1
            elif code == 61:
                if offset + 2 > len(data):
                    break
                literal_len = (data[offset] | (data[offset + 1] << 8)) + 1
                offset += 2
            elif code == 62:
                if offset + 3 > len(data):
                    break
                literal_len = (data[offset] | (data[offset + 1] << 8) |
                              (data[offset + 2] << 16)) + 1
                offset += 3
            elif code == 63:
                if offset + 4 > len(data):
                    break
                literal_len = (data[offset] | (data[offset + 1] << 8) |
                              (data[offset + 2] << 16) |
                              (data[offset + 3] << 24)) + 1
                offset += 4
            else:
                break

            if literal_len <= 0:
                break
            if offset + literal_len > len(data):
                break
            if pos + literal_len > uncompressed_len:
                actual = min(literal_len, uncompressed_len - pos)
                result[pos:pos + actual] = data[offset:offset + actual]
                pos += actual
                break

            result[pos:pos + literal_len] = data[offset:offset + literal_len]
            pos += literal_len
            offset += literal_len

        elif tag_type == 1:
            if offset >= len(data):
                break
            length = ((tag >> 2) & 0x07) + 4
            copy_offset = ((tag >> 5) & 0x07) << 8 | data[offset]
            offset += 1
            if copy_offset == 0 or copy_offset > pos:
                break
            src = pos - copy_offset
            for i in range(length):
                if pos >= uncompressed_len:
                    break
                result[pos] = result[src + i]
                pos += 1

        elif tag_type == 2:
            if offset + 2 > len(data):
                break
            length = ((tag >> 2) & 0x3F) + 4
            copy_offset = data[offset] | (data[offset + 1] << 8)
            offset += 2
            if copy_offset == 0 or copy_offset > pos:
                break
            src = pos - copy_offset
            for i in range(length):
                if pos >= uncompressed_len:
                    break
                result[pos] = result[src + i]
                pos += 1

        elif tag_type == 3:
            if offset + 4 > len(data):
                break
            length = ((tag >> 2) & 0x3F) + 4
            copy_offset = (data[offset] | (data[offset + 1] << 8) |
                          (data[offset + 2] << 16) | (data[offset + 3] << 24))
            offset += 4
            if copy_offset == 0 or copy_offset > pos:
                break
            src = pos - copy_offset
            for i in range(length):
                if pos >= uncompressed_len:
                    break
                result[pos] = result[src + i]
                pos += 1

    return bytes(result[:pos])


def _parse_block_entries(block_data, config=StorageConfig):
    if len(block_data) < 4:
        return []

    num_restarts = struct.unpack('<I', block_data[-4:])[0]
    max_restarts = (len(block_data) - 4) // 4
    if num_restarts > max_restarts or num_restarts > config.LEVELDB_MAX_RESTARTS:
        return []

    restart_end = len(block_data) - 4
    restart_start = restart_end - (num_restarts * 4)
    if restart_start < 0:
        return []

    entries = []
    offset = 0
    last_key = b''

    while offset < restart_start:
        try:
            shared, new_offset = _read_varint(block_data, offset)
            unshared, new_offset = _read_varint(block_data, new_offset)
            value_len, new_offset = _read_varint(block_data, new_offset)
        except Exception:
            break

        if shared > len(last_key):
            break
        if unshared > config.LEVELDB_MAX_UNSHARED or value_len > config.LEVELDB_MAX_VALUE_LEN:
            break
        if unshared == 0 and shared == 0:
            break
        if new_offset + unshared + value_len > restart_start:
            break

        key = last_key[:shared] + block_data[new_offset:new_offset + unshared]
        new_offset += unshared
        value = block_data[new_offset:new_offset + value_len]
        new_offset += value_len

        entries.append((key, value))
        last_key = key
        offset = new_offset

    return entries


def _read_block(data, offset, size, config=StorageConfig):
    if offset + size > len(data) or size < 4:
        return []
    if offset + size + config.LEVELDB_BLOCK_TRAILER_SIZE > len(data):
        return []

    compression_type = data[offset + size]
    block_data_compressed = data[offset:offset + size]

    if compression_type == config.COMPRESSION_NONE:
        block_data = block_data_compressed
    elif compression_type == config.COMPRESSION_SNAPPY:
        block_data = _decompress_pure_python(block_data_compressed)
    else:
        return []

    if not block_data:
        return []
    return _parse_block_entries(block_data)


def _read_sstable(path, config=StorageConfig):
    try:
        with open(path, 'rb') as f:
            data = f.read()
    except Exception:
        return []

    if len(data) < config.LEVELDB_FOOTER_SIZE:
        return []

    footer = data[-config.LEVELDB_FOOTER_SIZE:]
    magic = struct.unpack('<Q', footer[-8:])[0]
    if magic != config.LEVELDB_MAGIC:
        return []

    try:
        off = 0
        meta_offset, off = _read_varint(footer, off)
        meta_size, off = _read_varint(footer, off)
        index_offset, off = _read_varint(footer, off)
        index_size, off = _read_varint(footer, off)
    except Exception:
        return []

    if index_offset + index_size > len(data):
        return []

    index_entries = _read_block(data, index_offset, index_size)
    all_entries = []

    for key, value in index_entries:
        try:
            off2 = 0
            data_offset, off2 = _read_varint(value, off2)
            data_size, off2 = _read_varint(value, off2)
        except Exception:
            continue
        if data_size == 0 or data_offset + data_size > len(data):
            continue
        block_entries = _read_block(data, data_offset, data_size)
        all_entries.extend(block_entries)

    return all_entries


def _parse_write_batch(data, config=StorageConfig):
    if len(data) < 12:
        return []
    count = struct.unpack('<I', data[8:12])[0]
    entries = []
    offset = 12
    for _ in range(count):
        if offset >= len(data):
            break
        type_ = data[offset]
        offset += 1
        if type_ == 1:
            try:
                key_len, offset = _read_varint(data, offset)
                key = data[offset:offset + key_len]
                offset += key_len
                val_len, offset = _read_varint(data, offset)
                val = data[offset:offset + val_len]
                offset += val_len
                entries.append((key, val))
            except Exception:
                break
        elif type_ == 0:
            try:
                key_len, offset = _read_varint(data, offset)
                key = data[offset:offset + key_len]
                offset += key_len
                entries.append((key, None))
            except Exception:
                break
    return entries


def _read_log_file(path, config=StorageConfig):
    try:
        with open(path, 'rb') as f:
            data = f.read()
    except Exception:
        return []

    entries = []
    block_start = 0
    pending = None

    while block_start < len(data):
        offset = block_start
        while offset + config.LEVELDB_WAL_HEADER_SIZE <= block_start + config.LEVELDB_WAL_BLOCK_SIZE:
            remaining = (block_start + config.LEVELDB_WAL_BLOCK_SIZE) - offset
            if remaining < config.LEVELDB_WAL_HEADER_SIZE:
                break

            length = struct.unpack('<H', data[offset + 4:offset + 6])[0]
            record_type = data[offset + 6]

            if offset + config.LEVELDB_WAL_HEADER_SIZE + length > block_start + config.LEVELDB_WAL_BLOCK_SIZE:
                break

            record_data = data[offset + config.LEVELDB_WAL_HEADER_SIZE:offset + config.LEVELDB_WAL_HEADER_SIZE + length]
            offset += config.LEVELDB_WAL_HEADER_SIZE + length

            if record_type == 0:
                break
            if record_type == 1:
                pending = None
                entries.extend(_parse_write_batch(record_data))
            elif record_type == 2:
                pending = bytearray(record_data)
            elif record_type == 3:
                if pending is not None:
                    pending.extend(record_data)
            elif record_type == 4:
                if pending is not None:
                    pending.extend(record_data)
                    entries.extend(_parse_write_batch(bytes(pending)))
                    pending = None

        block_start += config.LEVELDB_WAL_BLOCK_SIZE

    return entries


class LevelDB:

    def __init__(self, display=ConsoleDisplay(DisplayConfig), config=StorageConfig):
        self.display = display
        self.config = config
        self.snappy = Snappy(display)

    def read_folder(self, db_path):
        db_path = Path(db_path)
        if not db_path.exists():
            return {}

        entries = {}

        for ldb_file in sorted(db_path.glob('*.ldb')):
            try:
                file_entries = _read_sstable(ldb_file, self.config)
                for key, value in file_entries:
                    if value is not None:
                        entries[key] = value
            except Exception as e:
                self.display.print_warning(f'Could not read {ldb_file.name}: {e}')

        for sst_file in sorted(db_path.glob('*.sst')):
            try:
                file_entries = _read_sstable(sst_file, self.config)
                for key, value in file_entries:
                    if value is not None:
                        entries[key] = value
            except Exception as e:
                self.display.print_warning(f'Could not read {sst_file.name}: {e}')

        for log_file in sorted(db_path.glob('*.log')):
            try:
                log_entries = _read_log_file(log_file, self.config)
                for key, value in log_entries:
                    if value is None:
                        entries.pop(key, None)
                    else:
                        entries[key] = value
            except Exception as e:
                self.display.print_warning(f'Could not read {log_file.name}: {e}')

        return entries

    def parse_ls_key(self, key_bytes, config=StorageConfig):
        for prefix in config.META_PREFIXES:
            if key_bytes.startswith(prefix):
                return None

        sep_idx = key_bytes.find(config.NEW_FORMAT_SEPARATOR)
        if sep_idx >= 0:
            origin_part = key_bytes[:sep_idx]
            rest = key_bytes[sep_idx + 2:]
        else:
            sep_idx = key_bytes.find(config.OLD_FORMAT_SEPARATOR)
            if sep_idx < 0:
                return None
            origin_part = key_bytes[:sep_idx]
            rest = key_bytes[sep_idx + 1:]

        if origin_part.startswith(config.ORIGIN_PREFIX):
            origin_part = origin_part[1:]

        while origin_part and origin_part[0] in (0, 1, 2, 3, 4, 5):
            origin_part = origin_part[1:]

        if config.PARTITION_SEPARATOR in origin_part:
            origin_part = origin_part.split(config.PARTITION_SEPARATOR, 1)[0]

        origin_part = origin_part.rstrip(b'\x00')
        if not origin_part:
            return None

        null_in_rest = rest.find(config.TIMESTAMP_MARKER)
        if null_in_rest >= 0:
            ls_key = rest[:null_in_rest]
        else:
            ls_key = rest

        try:
            origin_str = origin_part.decode('utf-8', errors='replace')
        except Exception:
            return None
        if not origin_str:
            return None

        try:
            ls_key_str = ls_key.decode('utf-8', errors='replace')
        except Exception:
            ls_key_str = ls_key.decode('latin-1', errors='replace')

        if not origin_str.startswith(('http://', 'https://')):
            if '://' not in origin_str:
                origin_str = 'https://' + origin_str

        try:
            parsed = urlparse(origin_str)
            scheme = parsed.scheme or 'https'
            host = parsed.hostname or ''
            if not host:
                return None
            origin = f'{scheme}://{host}'
            return (origin, ls_key_str, scheme, host)
        except Exception:
            return None

    def parse_ls_value(self, value_bytes, config=StorageConfig):
        if not value_bytes:
            return ''

        if value_bytes[0] in config.VALID_TYPE_MARKERS:
            value_bytes = value_bytes[1:]

        if len(value_bytes) >= 2 and len(value_bytes) % 2 == 0:
            zero_count = value_bytes[1::2].count(0)
            if zero_count > len(value_bytes) // config.UTF16_DETECTION_RATIO:
                try:
                    return value_bytes.decode('utf-16-le', errors='replace')
                except Exception:
                    pass

        try:
            return value_bytes.decode('utf-8', errors='replace')
        except Exception:
            return value_bytes.decode('latin-1', errors='replace')
