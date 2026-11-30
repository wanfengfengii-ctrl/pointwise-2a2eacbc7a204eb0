def build_pending_items(coverage):
    return [
        {'kind': 'awaiting_feedback', 'sheet_no': item.sheet_no, 'round': item.round, 'role': item.role}
        for item in coverage if not item.reviewed
    ]
