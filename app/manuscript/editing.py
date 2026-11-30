from app.manuscript.drafts import open_draft, read_draft, save_draft
from app.manuscript.lineage import allocate_line_identity, index_release_positions
from app.manuscript.releases import read_current_release, read_release
from app.storage import ContractError, identifier, label, ordinal, require_fields
from app.timing.roles import validate_role_assignments


_ACTION_FIELDS = {
    'move': ('from', 'to'),
    'copy': ('from', 'to'),
    'delete': ('position',),
    'insert': ('at', 'line'),
    'annotate': ('position', 'changes'),
    'roles': ('roles',),
}
_ANNOTATIONS = ('section', 'role', 'read_beats', 'pause_beats')


def start_edit(db, manuscript, base_version, roles=None):
    identifier(manuscript, 'manuscript')
    if base_version is not None:
        ordinal(base_version, 'base_version')
        read_release(db, manuscript, base_version)
    current = read_current_release(db, manuscript)
    head = current['version'] if current else None
    if head != base_version:
        raise ContractError(409, 'stale_base', '请从当前正式版开启草稿。')
    if roles is None:
        if current is None:
            raise ContractError(400, 'invalid_roles', '首稿须提供角色表。')
        roles = current['roles']
    validate_role_assignments(roles, [])
    lines = []
    if current is not None:
        positions = index_release_positions(db, manuscript, head)
        identities = {position: identity for identity, position in positions.items()}
        lines = [
            {**line, 'line_id': identities[position]}
            for position, line in enumerate(current['lines'], 1)
        ]
    return open_draft(db, manuscript, base_version, roles, lines)


def _position(action, field, limit):
    position = action[field]
    if type(position) is not int or not 1 <= position <= limit:
        raise ContractError(400, 'edit_position_out_of_bounds', f'{field} 超出本步草稿句位。')
    return position - 1


def _validate_labels(line):
    for field in ('text', 'section', 'role'):
        if field in line:
            label(line[field], field)


def apply_edit_actions(db, draft_id, actions):
    draft = read_draft(db, draft_id)
    if draft['published_version'] is not None:
        raise ContractError(409, 'draft_published', '已定稿的草稿不可编辑。')
    if not isinstance(actions, list) or not actions:
        raise ContractError(400, 'invalid_edit', '请提供至少一个有序编辑动作。')
    lines = draft['lines']
    roles = draft['roles']
    for action in actions:
        if not isinstance(action, dict) or not isinstance(action.get('op'), str):
            raise ContractError(400, 'invalid_edit', '每个动作须有有效的 op。')
        operation = action['op']
        fields = _ACTION_FIELDS.get(operation)
        if fields is None:
            raise ContractError(400, 'invalid_edit', '未知的编排动作。')
        require_fields(action, ('op', *fields), code='invalid_edit')
        if operation == 'move':
            line = lines.pop(_position(action, 'from', len(lines)))
            lines.insert(_position(action, 'to', len(lines) + 1), line)
        elif operation == 'copy':
            source = lines[_position(action, 'from', len(lines))]
            destination = _position(action, 'to', len(lines) + 1)
            identity = allocate_line_identity(db, draft['manuscript'])
            lines.insert(destination, {**source, 'line_id': identity})
        elif operation == 'delete':
            lines.pop(_position(action, 'position', len(lines)))
        elif operation == 'insert':
            destination = _position(action, 'at', len(lines) + 1)
            line = require_fields(action['line'], ('text', 'section', 'role', 'read_beats'), ('pause_beats',), code='invalid_edit')
            _validate_labels(line)
            identity = allocate_line_identity(db, draft['manuscript'])
            lines.insert(destination, {**line, 'pause_beats': line.get('pause_beats'), 'line_id': identity})
        elif operation == 'annotate':
            index = _position(action, 'position', len(lines))
            changes = require_fields(action['changes'], (), _ANNOTATIONS, code='invalid_edit')
            if not changes:
                raise ContractError(400, 'invalid_edit', '标注动作须提供待修改的字段。')
            _validate_labels(changes)
            lines[index].update(changes)
        else:
            validate_role_assignments(action['roles'], [])
            roles = action['roles']
    return save_draft(db, draft_id, roles, lines)
