from urllib.parse import urlparse

from config import AppConfig


class Validation:

    def is_valid_origin(self, s, config=AppConfig):
        if not s:
            return False
        if '\x00' in s or '\x01' in s:
            return False
        for bad_char in ('<', '>', '"', '|', '?', '*'):
            if bad_char in s:
                return False
        return True

    def is_valid_ls_key(self, s, config=AppConfig):
        if not s:
            return False
        if '\x00' in s:
            return False
        if len(s) > 65536:
            return False
        return True

    def is_valid_cookie_name(self, s, config=AppConfig):
        if s is None:
            return False
        if '\x00' in s:
            return False
        if len(s) > 4096:
            return False
        return True

    def is_valid_host(self, s, config=AppConfig):
        if not s:
            return False
        if '\x00' in s or '\x01' in s:
            return False
        return True

    def is_valid_path(self, s, config=AppConfig):
        if not s:
            return True
        if '\x00' in s:
            return False
        if not s.startswith('/'):
            return False
        return True


class Cookie:

    def __init__(self, name='', value='', host='', path='/', expiry=0,
                 is_secure=0, is_http_only=0, same_site=1, scheme_map=3,
                 origin_attributes='', last_accessed=0, creation_time=0):
        self.name = name
        self.value = value
        self.host = host
        self.path = path
        self.expiry = expiry
        self.is_secure = is_secure
        self.is_http_only = is_http_only
        self.same_site = same_site
        self.scheme_map = scheme_map
        self.origin_attributes = origin_attributes
        self.last_accessed = last_accessed
        self.creation_time = creation_time

    def is_session(self, config=AppConfig):
        return self.expiry <= 0

    def is_expired(self, now_epoch, config=AppConfig):
        if self.expiry <= 0:
            return False
        return self.expiry < now_epoch

    def domain_has_dot(self, config=AppConfig):
        return self.host.startswith('.')

    def to_dict(self, config=AppConfig):
        return {
            'name': self.name,
            'value': self.value,
            'host': self.host,
            'path': self.path,
            'expiry': self.expiry,
            'isSecure': self.is_secure,
            'isHttpOnly': self.is_http_only,
            'sameSite': self.same_site,
            'schemeMap': self.scheme_map,
            'originAttributes': self.origin_attributes,
        }

    @classmethod
    def from_dict(cls, data, config=AppConfig):
        return cls(
            name=data.get('name', ''),
            value=data.get('value', ''),
            host=data.get('host', ''),
            path=data.get('path', '/'),
            expiry=data.get('expiry', 0),
            is_secure=data.get('isSecure', 0),
            is_http_only=data.get('isHttpOnly', 0),
            same_site=data.get('sameSite', 1),
            scheme_map=data.get('schemeMap', 3),
            origin_attributes=data.get('originAttributes', ''),
        )

    @classmethod
    def from_rookiepy(cls, c, config=AppConfig):
        host = c.get('domain', '')
        same_site_raw = c.get('sameSite')
        if same_site_raw is None:
            same_site = 1
        elif isinstance(same_site_raw, int):
            same_site = 1 if same_site_raw == 0 else (0 if same_site_raw < 0 else same_site_raw)
        elif isinstance(same_site_raw, str):
            v = same_site_raw.lower()
            if v == 'lax':
                same_site = 1
            elif v == 'strict':
                same_site = 2
            elif v == 'none':
                same_site = 0
            else:
                same_site = 1
        else:
            same_site = 1

        return cls(
            name=c.get('name', ''),
            value=c.get('value', ''),
            host=host,
            path=c.get('path', '/') or '/',
            expiry=int(float(c.get('expiry') or c.get('expirationDate') or c.get('expires') or 0)),
            is_secure=1 if c.get('secure') else 0,
            is_http_only=1 if (c.get('httpOnly') or c.get('http_only')) else 0,
            same_site=same_site,
            scheme_map=3,
        )

    def __repr__(self):
        return f'Cookie({self.host} : {self.name})'


class StorageEntry:

    def __init__(self, origin='', key='', value='',
                 utf16_length=0, conversion_type=1, compression_type=0,
                 last_access_time=0):
        self.origin = origin
        self.key = key
        self.value = value
        self.utf16_length = utf16_length
        self.conversion_type = conversion_type
        self.compression_type = compression_type
        self.last_access_time = last_access_time

    def to_dict(self, config=AppConfig):
        return {
            'origin': self.origin,
            'key': self.key,
            'value': self.value,
            'utf16Length': self.utf16_length,
            'compressionType': self.compression_type,
        }

    @classmethod
    def from_dict(cls, data, config=AppConfig):
        return cls(
            origin=data.get('origin', ''),
            key=data.get('key', ''),
            value=data.get('value', ''),
            utf16_length=data.get('utf16Length', 0),
            compression_type=data.get('compressionType', 0),
        )

    def __repr__(self):
        return f'StorageEntry({self.origin} : {self.key})'
