from app.storage import ContractError, label


def validate_role_assignments(roles, lines):
    if not isinstance(roles, list) or not roles:
        raise ContractError(400, 'invalid_roles', '角色表须包含至少一个角色。')
    known = set()
    for role in roles:
        label(role, 'role')
        if role in known:
            raise ContractError(400, 'invalid_roles', '角色表中的角色须唯一。')
        known.add(role)
    if any(line['role'] not in known for line in lines):
        raise ContractError(400, 'invalid_role_assignment', '读句角色须列于本稿角色表。')


def resolve_role(roles, role):
    label(role, 'role')
    if role not in roles:
        raise ContractError(404, 'role_not_found', '该正式稿没有此角色。')
    return role


def select_role_rows(rows, role):
    return [row for row in rows if row['role'] == role]
