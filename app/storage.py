import json
import re
import sqlite3
from contextlib import closing, contextmanager


class ContractError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code


_IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}')
_MAX_ORDINAL = (1 << 63) - 1


def identifier(value, field):
    if not isinstance(value, str) or _IDENTIFIER.fullmatch(value) is None:
        raise ContractError(400, 'invalid_identifier', f'{field} 必须是 1–64 位有效标识。')
    return value


def ordinal(value, field):
    if type(value) is not int or not 1 <= value <= _MAX_ORDINAL:
        raise ContractError(400, 'invalid_ordinal', f'{field} 必须是正整数且在编号范围内。')
    return value


def label(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ContractError(400, 'invalid_text', f'{field} 必须为非空文本。')
    if any(0xD800 <= ord(character) <= 0xDFFF for character in value):
        raise ContractError(400, 'invalid_text', f'{field} 含无效 Unicode 字符。')
    return value


def require_fields(value, required, optional=(), *, code='invalid_fields'):
    required = set(required)
    if not isinstance(value, dict):
        raise ContractError(400, code, '需要一个 JSON 对象。')
    if required - value.keys() or value.keys() - required - set(optional):
        raise ContractError(400, code, '对象缺少必要字段或含有未知字段。')
    return value


def encode(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(',', ':'))


@contextmanager
def transaction(path, *, write=False):
    with closing(sqlite3.connect(path, isolation_level=None, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys = ON')
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        with db:
            yield db
