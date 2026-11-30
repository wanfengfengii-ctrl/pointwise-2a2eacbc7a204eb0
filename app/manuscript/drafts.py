import json

from app.storage import ContractError, encode


def ensure_draft_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS drafts (
            draft_id INTEGER PRIMARY KEY,
            manuscript TEXT NOT NULL,
            base_version INTEGER,
            payload TEXT,
            published_version INTEGER,
            CHECK ((payload IS NULL) = (published_version IS NOT NULL)),
            FOREIGN KEY (manuscript, base_version) REFERENCES releases (manuscript, version),
            FOREIGN KEY (manuscript, published_version) REFERENCES releases (manuscript, version)
        )
    ''')


def open_draft(db, manuscript, base_version, roles, lines):
    inserted = db.execute(
        'INSERT INTO drafts (manuscript, base_version, payload) VALUES (?, ?, ?)',
        (manuscript, base_version, encode({'roles': roles, 'lines': lines})),
    )
    return read_draft(db, inserted.lastrowid)


def read_draft(db, draft_id):
    row = db.execute('SELECT * FROM drafts WHERE draft_id = ?', (draft_id,)).fetchone()
    if row is None:
        raise ContractError(404, 'draft_not_found', '找不到该工作草稿。')
    draft = dict(row)
    payload = draft.pop('payload')
    if payload is None:
        return {**draft, 'roles': [], 'lines': []}
    return {**draft, **json.loads(payload)}


def save_draft(db, draft_id, roles, lines):
    updated = db.execute(
        'UPDATE drafts SET payload = ? WHERE draft_id = ? AND published_version IS NULL',
        (encode({'roles': roles, 'lines': lines}), draft_id),
    )
    if updated.rowcount != 1:
        raise ContractError(409, 'draft_published', '已定稿的草稿不可编辑。')
    return read_draft(db, draft_id)


def mark_draft_published(db, draft_id, version):
    updated = db.execute(
        '''UPDATE drafts SET published_version = ?, payload = NULL
           WHERE draft_id = ? AND published_version IS NULL''',
        (version, draft_id),
    )
    if updated.rowcount != 1:
        raise ContractError(409, 'draft_published', '该草稿已经定稿。')
