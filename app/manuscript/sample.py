import json
from pathlib import Path

from app.manuscript.editing import apply_edit_actions, start_edit
from app.manuscript.releases import publish_release, read_current_release
from app.storage import ContractError, identifier, require_fields


def read_sample_definition(path):
    with Path(path).open(encoding='utf-8') as source:
        definition = json.load(source)
    require_fields(definition, ('manuscript', 'roles', 'lines', 'scenes'), code='invalid_sample')
    identifier(definition['manuscript'], 'manuscript')
    if not isinstance(definition['lines'], list) or not definition['lines']:
        raise ContractError(400, 'invalid_sample', '样例须提供分句读稿。')
    if not isinstance(definition['scenes'], list) or not definition['scenes']:
        raise ContractError(400, 'invalid_sample', '样例须登记至少一个场次。')
    for scene in definition['scenes']:
        identifier(scene, 'scene')
    return definition


def ensure_sample_manuscript(db, definition):
    manuscript = definition['manuscript']
    current = read_current_release(db, manuscript)
    if current is None:
        draft = start_edit(db, manuscript, None, definition['roles'])
        draft_id = draft['draft_id']
        actions = [
            {'op': 'insert', 'at': position, 'line': line}
            for position, line in enumerate(definition['lines'], 1)
        ]
        apply_edit_actions(db, draft_id, actions)
        current = publish_release(db, draft_id)
    return {
        'release': current,
        'scenes': [(scene, manuscript) for scene in definition['scenes']],
    }
