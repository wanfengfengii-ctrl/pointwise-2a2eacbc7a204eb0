import json

from app.manuscript.drafts import mark_draft_published, read_draft
from app.manuscript.lineage import store_release_lineage
from app.storage import ContractError, encode, label
from app.timing.durations import normalize_pause_beats, validate_read_beats
from app.timing.roles import validate_role_assignments
from app.timing.sections import build_sections, validate_section_boundaries


def ensure_release_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS releases (
            manuscript TEXT NOT NULL,
            version INTEGER NOT NULL CHECK (version > 0),
            payload TEXT NOT NULL,
            PRIMARY KEY (manuscript, version)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS release_heads (
            manuscript TEXT PRIMARY KEY,
            version INTEGER NOT NULL,
            FOREIGN KEY (manuscript, version) REFERENCES releases (manuscript, version)
        )
    ''')


def _decode_release(row):
    return {'manuscript': row['manuscript'], 'version': row['version'], **json.loads(row['payload'])}


def read_release(db, manuscript, version):
    row = db.execute(
        'SELECT * FROM releases WHERE manuscript = ? AND version = ?', (manuscript, version),
    ).fetchone()
    if row is None:
        raise ContractError(404, 'release_not_found', '找不到该正式稿次。')
    return _decode_release(row)


def read_current_release(db, manuscript):
    row = db.execute('''
        SELECT r.* FROM release_heads AS h JOIN releases AS r USING (manuscript, version)
        WHERE h.manuscript = ?
    ''', (manuscript,)).fetchone()
    return _decode_release(row) if row else None


def publish_release(db, draft_id):
    draft = read_draft(db, draft_id)
    if draft['published_version'] is not None:
        raise ContractError(409, 'draft_published', '该草稿已经定稿。')
    manuscript = draft['manuscript']
    current = read_current_release(db, manuscript)
    head = current['version'] if current else None
    if head != draft['base_version']:
        raise ContractError(409, 'stale_base', '草稿基准已过期，当前正式版保持有效。')
    lines = draft['lines']
    if not lines:
        raise ContractError(400, 'empty_manuscript', '空稿不能定稿。')
    validate_role_assignments(draft['roles'], lines)
    sections = build_sections(lines)
    validate_section_boundaries(sections, len(lines))
    for line in lines:
        label(line['text'], 'text')
        validate_read_beats(line['read_beats'])
        normalize_pause_beats(line['pause_beats'])
    frozen_lines = [{key: value for key, value in line.items() if key != 'line_id'} for line in lines]
    payload = {'roles': draft['roles'], 'sections': sections, 'lines': frozen_lines}
    version = (head or 0) + 1
    db.execute('INSERT INTO releases VALUES (?, ?, ?)', (manuscript, version, encode(payload)))
    store_release_lineage(db, manuscript, version, lines)
    db.execute('''
        INSERT INTO release_heads (manuscript, version) VALUES (?, ?)
        ON CONFLICT (manuscript) DO UPDATE SET version = excluded.version
    ''', (manuscript, version))
    mark_draft_published(db, draft_id, version)
    return {'manuscript': manuscript, 'version': version, **payload}
