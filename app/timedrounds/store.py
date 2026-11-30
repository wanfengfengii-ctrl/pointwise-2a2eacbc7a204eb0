"""弹性试排的存储：试排轮、试排回批原执与已交起拍。"""

import json

from app.storage import ContractError, encode


def ensure_timed_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS timed_rounds (
            scene TEXT NOT NULL REFERENCES scenes (scene),
            round_no INTEGER NOT NULL CHECK (round_no > 0),
            version INTEGER NOT NULL CHECK (version > 0),
            anchors_json TEXT NOT NULL,
            elastic_json TEXT NOT NULL,
            PRIMARY KEY (scene, round_no)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS timed_pauses (
            pause_no INTEGER PRIMARY KEY,
            request_id TEXT NOT NULL UNIQUE,
            scene TEXT NOT NULL,
            round_no INTEGER NOT NULL,
            version INTEGER NOT NULL,
            sheet_no INTEGER NOT NULL REFERENCES sheets (sheet_no),
            sheet_position INTEGER NOT NULL CHECK (sheet_position > 0),
            release_position INTEGER NOT NULL CHECK (release_position > 0),
            pause_beats INTEGER NOT NULL CHECK (pause_beats BETWEEN 1 AND 4),
            FOREIGN KEY (scene, round_no) REFERENCES timed_rounds (scene, round_no)
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS timed_pauses_by_round ON timed_pauses (scene, round_no, pause_no)')
    db.execute('''
        CREATE TABLE IF NOT EXISTS timed_commits (
            scene TEXT NOT NULL,
            round_no INTEGER NOT NULL,
            position INTEGER NOT NULL CHECK (position > 0),
            start_beat INTEGER NOT NULL CHECK (start_beat >= 0),
            sheet_no INTEGER NOT NULL REFERENCES sheets (sheet_no),
            PRIMARY KEY (scene, round_no, position),
            FOREIGN KEY (scene, round_no) REFERENCES timed_rounds (scene, round_no)
        )
    ''')


def _decode_round(row):
    return {
        'scene': row['scene'],
        'round': row['round_no'],
        'version': row['version'],
        'anchors': json.loads(row['anchors_json']),
        'elastic': {int(position): tuple(bounds) for position, bounds in json.loads(row['elastic_json']).items()},
    }


def store_timed_round(db, scene, round_no, version, anchors, elastic):
    elastic_json = {str(position): list(bounds) for position, bounds in elastic.items()}
    db.execute(
        'INSERT INTO timed_rounds (scene, round_no, version, anchors_json, elastic_json) VALUES (?, ?, ?, ?, ?)',
        (scene, round_no, version, encode(anchors), encode(elastic_json)),
    )


def find_timed_round(db, scene, round_no):
    row = db.execute(
        'SELECT * FROM timed_rounds WHERE scene = ? AND round_no = ?', (scene, round_no),
    ).fetchone()
    return _decode_round(row) if row else None


def read_timed_round(db, scene, round_no):
    timed = find_timed_round(db, scene, round_no)
    if timed is None:
        raise ContractError(404, 'timed_round_not_found', '找不到该试排轮。')
    return timed


def round_has_sheets(db, scene, round_no):
    return db.execute(
        'SELECT 1 FROM sheets WHERE scene = ? AND round_no = ?', (scene, round_no),
    ).fetchone() is not None


def _decode_pause(row):
    return {
        'scene': row['scene'],
        'round': row['round_no'],
        'version': row['version'],
        'request_id': row['request_id'],
        'pause_beats': row['pause_beats'],
        'source': {
            'sheet_no': row['sheet_no'],
            'sheet_position': row['sheet_position'],
            'release_position': row['release_position'],
        },
    }


def store_timed_pause(db, request_id, scene, round_no, version, sheet_no, sheet_position, release_position, pause_beats):
    inserted = db.execute('''
        INSERT INTO timed_pauses (
            request_id, scene, round_no, version, sheet_no, sheet_position, release_position, pause_beats
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (request_id, scene, round_no, version, sheet_no, sheet_position, release_position, pause_beats))
    row = db.execute('SELECT * FROM timed_pauses WHERE pause_no = ?', (inserted.lastrowid,)).fetchone()
    return _decode_pause(row)


def find_timed_pause_request(db, request_id):
    row = db.execute('SELECT * FROM timed_pauses WHERE request_id = ?', (request_id,)).fetchone()
    return _decode_pause(row) if row else None


def list_effective_pauses(db, scene, round_no):
    """返回当前采用的已准停顿映射与有效原执列表（按受理顺序）。"""
    rows = db.execute(
        'SELECT * FROM timed_pauses WHERE scene = ? AND round_no = ? ORDER BY pause_no', (scene, round_no),
    ).fetchall()
    latest = {}
    for row in rows:
        latest[row['release_position']] = row['pause_no']
    effective = [row for row in rows if latest[row['release_position']] == row['pause_no']]
    confirmed = {row['release_position']: row['pause_beats'] for row in effective}
    return confirmed, [_decode_pause(row) for row in effective]


def record_commits(db, scene, round_no, sheet_no, rows):
    """角色首单所列起拍成为本轮承诺，后续单不覆盖首单出处。"""
    for row in rows:
        db.execute(
            'INSERT INTO timed_commits VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING',
            (scene, round_no, row['position'], row['start_beat'], sheet_no),
        )


def list_commits(db, scene, round_no):
    rows = db.execute(
        'SELECT * FROM timed_commits WHERE scene = ? AND round_no = ?', (scene, round_no),
    ).fetchall()
    return {row['position']: {'start_beat': row['start_beat'], 'sheet_no': row['sheet_no']} for row in rows}
