from app.storage import ContractError, label


def build_sections(lines):
    sections = []
    for position, line in enumerate(lines, 1):
        name = label(line['section'], 'section')
        if sections and sections[-1]['section'] == name:
            sections[-1]['last_position'] = position
        else:
            sections.append({'section': name, 'first_position': position, 'last_position': position})
    return sections


def validate_section_boundaries(sections, line_count):
    next_position = 1
    seen = set()
    for section in sections:
        name = section['section']
        end = section['last_position']
        if name in seen or section['first_position'] != next_position or not next_position <= end <= line_count:
            raise ContractError(400, 'invalid_sections', '每个段名须对应一个连续段，段界须覆盖全部句子。')
        seen.add(name)
        next_position = end + 1
    if next_position != line_count + 1:
        raise ContractError(400, 'invalid_sections', '段界未覆盖全部句子。')
