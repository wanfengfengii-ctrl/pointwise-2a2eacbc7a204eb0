def ensure_close_request_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS close_requests (
            request_id TEXT PRIMARY KEY,
            archive_no INTEGER NOT NULL REFERENCES archives (archive_no)
        )
    ''')


def find_close_request(db, request_id):
    row = db.execute('''
        SELECT a.scene, a.archive_no FROM close_requests AS r
        JOIN archives AS a USING (archive_no) WHERE r.request_id = ?
    ''', (request_id,)).fetchone()
    return dict(row) if row else None


def record_close_request(db, request_id, archive_no):
    db.execute('INSERT INTO close_requests VALUES (?, ?)', (request_id, archive_no))
