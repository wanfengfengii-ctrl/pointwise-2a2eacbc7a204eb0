def ensure_lineage_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS line_identities (
            line_id INTEGER PRIMARY KEY,
            manuscript TEXT NOT NULL,
            UNIQUE (manuscript, line_id)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS release_lineage (
            manuscript TEXT NOT NULL,
            version INTEGER NOT NULL,
            position INTEGER NOT NULL CHECK (position > 0),
            line_id INTEGER NOT NULL,
            PRIMARY KEY (manuscript, version, position),
            UNIQUE (manuscript, version, line_id),
            FOREIGN KEY (manuscript, version) REFERENCES releases (manuscript, version),
            FOREIGN KEY (manuscript, line_id) REFERENCES line_identities (manuscript, line_id)
        )
    ''')


def allocate_line_identity(db, manuscript):
    inserted = db.execute('INSERT INTO line_identities (manuscript) VALUES (?)', (manuscript,))
    return inserted.lastrowid


def store_release_lineage(db, manuscript, version, lines):
    db.executemany(
        'INSERT INTO release_lineage (manuscript, version, position, line_id) VALUES (?, ?, ?, ?)',
        ((manuscript, version, position, line['line_id']) for position, line in enumerate(lines, 1)),
    )


def read_line_identity(db, manuscript, version, position):
    row = db.execute(
        'SELECT line_id FROM release_lineage WHERE manuscript = ? AND version = ? AND position = ?',
        (manuscript, version, position),
    ).fetchone()
    return row['line_id'] if row else None


def index_release_positions(db, manuscript, version):
    rows = db.execute(
        'SELECT line_id, position FROM release_lineage WHERE manuscript = ? AND version = ?',
        (manuscript, version),
    )
    return {row['line_id']: row['position'] for row in rows}
