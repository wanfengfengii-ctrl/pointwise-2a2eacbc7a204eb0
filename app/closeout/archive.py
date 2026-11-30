import json

from app.storage import ContractError, encode


def ensure_archive_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS archives (
            archive_no INTEGER PRIMARY KEY,
            scene TEXT NOT NULL UNIQUE REFERENCES scenes (scene),
            payload TEXT NOT NULL
        )
    ''')


def store_archive(db, scene, payload):
    inserted = db.execute('INSERT INTO archives (scene, payload) VALUES (?, ?)', (scene, encode(payload)))
    return read_archive(db, inserted.lastrowid)


def _decode_archive(row):
    return {'archive_no': row['archive_no'], 'scene': row['scene'], **json.loads(row['payload'])}


def read_archive(db, archive_no):
    row = db.execute('SELECT * FROM archives WHERE archive_no = ?', (archive_no,)).fetchone()
    if row is None:
        raise ContractError(404, 'archive_not_found', '找不到该场册。')
    return _decode_archive(row)


def find_scene_archive(db, scene):
    row = db.execute('SELECT * FROM archives WHERE scene = ?', (scene,)).fetchone()
    return _decode_archive(row) if row else None
