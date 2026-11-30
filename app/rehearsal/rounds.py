from app.storage import ContractError, identifier, ordinal


def ensure_round_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS scenes (
            scene TEXT PRIMARY KEY,
            manuscript TEXT NOT NULL
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS rounds (
            scene TEXT NOT NULL REFERENCES scenes (scene),
            round_no INTEGER NOT NULL CHECK (round_no > 0),
            PRIMARY KEY (scene, round_no)
        )
    ''')


def register_scene(db, scene, manuscript):
    identifier(scene, 'scene')
    identifier(manuscript, 'manuscript')
    db.execute('INSERT INTO scenes VALUES (?, ?) ON CONFLICT (scene) DO NOTHING', (scene, manuscript))
    existing = read_scene(db, scene)
    if existing['manuscript'] != manuscript:
        raise ContractError(409, 'scene_binding_conflict', '该场次已绑定另一稿件。')
    return existing


def read_scene(db, scene):
    row = db.execute('SELECT * FROM scenes WHERE scene = ?', (scene,)).fetchone()
    if row is None:
        raise ContractError(404, 'scene_not_found', '找不到该场次。')
    return dict(row)


def ensure_round(db, scene, round_no):
    ordinal(round_no, 'round')
    db.execute('INSERT INTO rounds VALUES (?, ?) ON CONFLICT DO NOTHING', (scene, round_no))
