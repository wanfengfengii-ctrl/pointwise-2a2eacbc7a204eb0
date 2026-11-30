import json

from app.storage import ContractError, encode


_SHEET_FIELDS = 'sheet_no, scene, round_no AS round, role, request_id, manuscript, version'


def ensure_sheet_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS sheets (
            sheet_no INTEGER PRIMARY KEY,
            scene TEXT NOT NULL,
            round_no INTEGER NOT NULL,
            role TEXT NOT NULL,
            request_id TEXT NOT NULL,
            manuscript TEXT NOT NULL,
            version INTEGER NOT NULL,
            rows_json TEXT NOT NULL,
            UNIQUE (scene, round_no, role, request_id),
            FOREIGN KEY (scene, round_no) REFERENCES rounds (scene, round_no),
            FOREIGN KEY (manuscript, version) REFERENCES releases (manuscript, version)
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS sheets_by_scene ON sheets (scene, sheet_no)')


def store_sheet(db, scene, round_no, role, request_id, release, rows):
    inserted = db.execute('''
        INSERT INTO sheets (scene, round_no, role, request_id, manuscript, version, rows_json)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (scene, round_no, role, request_id, release['manuscript'], release['version'], encode(rows)))
    return read_sheet(db, inserted.lastrowid)


def _decode_sheet(row):
    sheet = dict(row)
    sheet['rows'] = json.loads(sheet.pop('rows_json'))
    return sheet


def find_issued_request(db, scene, round_no, role, request_id):
    row = db.execute(f'''
        SELECT {_SHEET_FIELDS}, rows_json FROM sheets
        WHERE scene = ? AND round_no = ? AND role = ? AND request_id = ?
    ''', (scene, round_no, role, request_id)).fetchone()
    return _decode_sheet(row) if row else None


def read_sheet(db, sheet_no):
    row = db.execute(
        f'SELECT {_SHEET_FIELDS}, rows_json FROM sheets WHERE sheet_no = ?', (sheet_no,),
    ).fetchone()
    if row is None:
        raise ContractError(404, 'sheet_not_found', '找不到该练读单。')
    return _decode_sheet(row)


def list_issued_sheets(db, scene):
    rows = db.execute(f'SELECT {_SHEET_FIELDS} FROM sheets WHERE scene = ? ORDER BY sheet_no', (scene,))
    return [dict(row) for row in rows]
