from app.rehearsal.sheets import read_sheet
from app.storage import ContractError, ordinal


def resolve_sheet_origin(db, sheet_no, position):
    ordinal(sheet_no, 'sheet_no')
    ordinal(position, 'position')
    sheet = read_sheet(db, sheet_no)
    if position > len(sheet['rows']):
        raise ContractError(400, 'sheet_position_out_of_bounds', '句位超出原角色练读单。')
    row = sheet['rows'][position - 1]
    return {
        'sheet_no': sheet_no,
        'sheet_position': position,
        'scene': sheet['scene'],
        'manuscript': sheet['manuscript'],
        'version': sheet['version'],
        'release_position': row['position'],
    }
