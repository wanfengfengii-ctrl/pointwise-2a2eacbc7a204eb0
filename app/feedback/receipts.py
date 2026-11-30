from app.storage import ContractError


_SOURCE_FIELDS = ('sheet_no', 'sheet_position', 'scene', 'manuscript', 'version', 'release_position')


def ensure_receipt_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS feedback_receipts (
            feedback_no INTEGER PRIMARY KEY,
            request_id TEXT NOT NULL UNIQUE,
            sheet_no INTEGER NOT NULL REFERENCES sheets (sheet_no),
            sheet_position INTEGER NOT NULL CHECK (sheet_position > 0),
            scene TEXT NOT NULL REFERENCES scenes (scene),
            manuscript TEXT NOT NULL,
            version INTEGER NOT NULL,
            release_position INTEGER NOT NULL CHECK (release_position > 0),
            comment TEXT NOT NULL,
            pause_beats INTEGER CHECK (pause_beats BETWEEN 1 AND 4),
            FOREIGN KEY (manuscript, version) REFERENCES releases (manuscript, version)
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS feedback_by_sheet ON feedback_receipts (sheet_no, feedback_no)')
    db.execute('CREATE INDEX IF NOT EXISTS feedback_by_scene ON feedback_receipts (scene, feedback_no)')


def _decode_receipt(row):
    number = row['feedback_no']
    return {
        'feedback_no': number,
        'request_id': row['request_id'],
        'source': {field: row[field] for field in _SOURCE_FIELDS},
        'comment': row['comment'],
        'pause_beats': row['pause_beats'],
        'receipt': {'status': 'accepted', 'acceptance_order': number},
    }


def find_feedback_request(db, request_id):
    row = db.execute('SELECT * FROM feedback_receipts WHERE request_id = ?', (request_id,)).fetchone()
    return _decode_receipt(row) if row else None


def store_feedback_receipt(db, request_id, source, comment, pause_beats):
    values = tuple(source[field] for field in _SOURCE_FIELDS)
    inserted = db.execute('''
        INSERT INTO feedback_receipts (
            request_id, sheet_no, sheet_position, scene, manuscript, version,
            release_position, comment, pause_beats
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (request_id, *values, comment, pause_beats))
    return read_feedback_receipt(db, inserted.lastrowid)


def read_feedback_receipt(db, feedback_no):
    row = db.execute('SELECT * FROM feedback_receipts WHERE feedback_no = ?', (feedback_no,)).fetchone()
    if row is None:
        raise ContractError(404, 'feedback_not_found', '找不到该受理号。')
    return _decode_receipt(row)


def list_sheet_receipts(db, sheet_no):
    rows = db.execute('SELECT * FROM feedback_receipts WHERE sheet_no = ? ORDER BY feedback_no', (sheet_no,))
    return [_decode_receipt(row) for row in rows]


def list_scene_receipts(db, scene):
    rows = db.execute('SELECT * FROM feedback_receipts WHERE scene = ? ORDER BY feedback_no', (scene,))
    return [_decode_receipt(row) for row in rows]
