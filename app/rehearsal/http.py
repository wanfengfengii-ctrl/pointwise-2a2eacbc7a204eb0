import argparse
import json
import logging
import sqlite3
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from app.closeout.archive import ensure_archive_schema, read_archive
from app.closeout.closing import close_scene
from app.closeout.requests import ensure_close_request_schema
from app.feedback.receipts import ensure_receipt_schema
from app.feedback.submissions import submit_feedback
from app.manuscript.drafts import ensure_draft_schema, read_draft
from app.manuscript.editing import apply_edit_actions, start_edit
from app.manuscript.lineage import ensure_lineage_schema
from app.manuscript.releases import ensure_release_schema, publish_release, read_current_release, read_release
from app.manuscript.sample import ensure_sample_manuscript, read_sample_definition
from app.rehearsal.issue import issue_sheet
from app.rehearsal.retrieval import get_original_feedback, get_original_sheet, get_sheet_feedback_history
from app.rehearsal.rounds import ensure_round_schema, register_scene
from app.rehearsal.sheets import ensure_sheet_schema
from app.storage import ContractError, encode, identifier, ordinal, require_fields, transaction
from app.timedrounds.pauses import submit_timed_pause
from app.timedrounds.rounds import get_timed_round, open_timed_round
from app.timedrounds.store import ensure_timed_schema
from app.timing.schedule import get_role_schedule


_MAX_BODY_BYTES = 1_048_576
_SAMPLE = Path(__file__).resolve().parents[2] / 'data' / 'sample.json'
_SCHEMA = (
    ensure_release_schema, ensure_draft_schema, ensure_lineage_schema, ensure_round_schema,
    ensure_sheet_schema, ensure_receipt_schema, ensure_archive_schema, ensure_close_request_schema,
    ensure_timed_schema,
)


def initialize_store(path, sample_path=None, *, scenes=()):
    with transaction(path, write=True) as db:
        for ensure_schema in _SCHEMA:
            ensure_schema(db)
        if sample_path is not None:
            sample = ensure_sample_manuscript(db, read_sample_definition(sample_path))
            for scene, manuscript in sample['scenes']:
                register_scene(db, scene, manuscript)
        for scene, manuscript in scenes:
            register_scene(db, scene, manuscript)


def _decimal(value, field):
    if not value.isascii() or not value.isdecimal() or len(value) > 19:
        raise ContractError(400, 'invalid_ordinal', f'{field} 须为十进制编号。')
    return ordinal(int(value), field)


def _public_draft(draft):
    return {
        **draft,
        'lines': [{key: value for key, value in line.items() if key != 'line_id'} for line in draft['lines']],
    }


def _schedule(db, manuscript, query):
    try:
        params = parse_qs(query, keep_blank_values=True, max_num_fields=8)
    except ValueError as error:
        raise ContractError(400, 'invalid_query', '无效的拍表查询参数。') from error
    require_fields(params, ('role',), ('version',), code='invalid_query')
    if any(len(values) != 1 for values in params.values()):
        raise ContractError(400, 'invalid_query', '每个查询参数只可出现一次。')
    version = _decimal(params['version'][0], 'version') if 'version' in params else None
    return get_role_schedule(db, identifier(manuscript, 'manuscript'), params['role'][0], version)


def _dispatch(db, method, parts, query, body):
    if query and not (method == 'GET' and len(parts) == 3 and parts[0] == 'manuscripts' and parts[2] == 'schedule'):
        raise ContractError(400, 'invalid_query', '此入口不接收查询参数。')
    match method, parts:
        case 'POST', ['drafts']:
            require_fields(body, ('manuscript', 'base_version'), ('roles',))
            return _public_draft(start_edit(db, body['manuscript'], body['base_version'], body.get('roles')))
        case 'GET', ['drafts', number]:
            return _public_draft(read_draft(db, _decimal(number, 'draft_id')))
        case 'POST', ['drafts', number, 'actions']:
            require_fields(body, ('actions',))
            return _public_draft(apply_edit_actions(db, _decimal(number, 'draft_id'), body['actions']))
        case 'POST', ['drafts', number, 'publish']:
            require_fields(body, ())
            return publish_release(db, _decimal(number, 'draft_id'))
        case 'GET', ['manuscripts', manuscript, 'releases', 'current']:
            current = read_current_release(db, identifier(manuscript, 'manuscript'))
            if current is None:
                raise ContractError(404, 'release_not_found', '该稿件没有正式版。')
            return current
        case 'GET', ['manuscripts', manuscript, 'releases', version]:
            return read_release(db, identifier(manuscript, 'manuscript'), _decimal(version, 'version'))
        case 'GET', ['manuscripts', manuscript, 'schedule']:
            return _schedule(db, manuscript, query)
        case 'POST', ['sheets']:
            require_fields(body, ('scene', 'round', 'role', 'request_id'))
            return issue_sheet(db, body['scene'], body['round'], body['role'], body['request_id'])
        case 'GET', ['sheets', number, 'feedback']:
            return get_sheet_feedback_history(db, _decimal(number, 'sheet_no'))
        case 'GET', ['sheets', number]:
            return get_original_sheet(db, _decimal(number, 'sheet_no'))
        case 'POST', ['feedback']:
            require_fields(body, ('request_id', 'sheet_no', 'position', 'comment'), ('pause_beats',))
            return submit_feedback(db, body['request_id'], body['sheet_no'], body['position'], body['comment'], body.get('pause_beats'))
        case 'GET', ['feedback', number]:
            return get_original_feedback(db, _decimal(number, 'feedback_no'))
        case 'POST', ['closeouts']:
            require_fields(body, ('scene', 'request_id'))
            return close_scene(db, body['scene'], body['request_id'])
        case 'GET', ['closeouts', number]:
            return read_archive(db, _decimal(number, 'archive_no'))
        case 'POST', ['timed-rounds']:
            require_fields(body, ('scene', 'round', 'version', 'anchors', 'elastic'))
            return open_timed_round(db, body['scene'], body['round'], body['version'], body['anchors'], body['elastic'])
        case 'GET', ['timed-rounds', scene, number]:
            return get_timed_round(db, scene, _decimal(number, 'round'))
        case 'POST', ['timed-rounds', scene, number, 'pauses']:
            require_fields(body, ('sheet_no', 'position', 'request_id', 'pause_beats'))
            return submit_timed_pause(
                db, scene, _decimal(number, 'round'), body['sheet_no'], body['position'],
                body['request_id'], body['pause_beats'],
            )
        case _:
            raise ContractError(404, 'route_not_found', '找不到该服务入口。')


def _invalid_constant(value):
    raise ValueError(f'非法 JSON 数值 {value}')


def _finite_float(value):
    result = float(value)
    if not -float('inf') < result < float('inf'):
        raise ValueError('JSON 数值超出可读范围。')
    return result


class JsonHandler(BaseHTTPRequestHandler):
    def __init__(self, *args, db_path, **kwargs):
        self.db_path = db_path
        super().__init__(*args, **kwargs)

    def do_GET(self):
        self._serve_json('GET')

    def do_POST(self):
        self._serve_json('POST')

    def log_message(self, format, *args):
        logging.getLogger(__name__).debug(format, *args)

    def _read_body(self):
        if self.headers.get_content_type() != 'application/json':
            raise ContractError(415, 'invalid_content_type', '请提交 application/json。')
        sizes = self.headers.get_all('Content-Length', [])
        if len(sizes) != 1 or not sizes[0].isascii() or not sizes[0].isdecimal() or len(sizes[0]) > 10:
            raise ContractError(400, 'invalid_content_length', '请提供有效的 Content-Length。')
        size = int(sizes[0])
        if size > _MAX_BODY_BYTES:
            raise ContractError(413, 'body_too_large', '请求超过 1 MiB。')
        try:
            return json.loads(self.rfile.read(size).decode('utf-8'), parse_constant=_invalid_constant, parse_float=_finite_float)
        except (ValueError, RecursionError) as error:
            raise ContractError(400, 'invalid_json', '需要有效的 UTF-8 JSON。') from error

    def _serve_json(self, method):
        try:
            try:
                parsed = urlsplit(self.path)
            except ValueError as error:
                raise ContractError(400, 'invalid_path', '无效的请求路径。') from error
            parts = [unquote(part) for part in parsed.path.split('/')[1:]]
            body = self._read_body() if method == 'POST' else None
            with transaction(self.db_path, write=method == 'POST') as db:
                result = _dispatch(db, method, parts, parsed.query, body)
                payload = encode(result).encode('utf-8')
            self._send(200, payload)
        except ContractError as error:
            self._send(error.status, encode({'error': error.code, 'message': str(error)}).encode('utf-8'))
        except sqlite3.Error:
            logging.getLogger(__name__).exception('SQLite 办理失败')
            self._send(500, encode({'error': 'storage_failure', 'message': '存储办理失败。'}).encode('utf-8'))

    def _send(self, status, payload):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def serve(path, port=8000, *, sample_path=None, scenes=()):
    initialize_store(path, sample_path, scenes=scenes)
    return ThreadingHTTPServer(('127.0.0.1', port), partial(JsonHandler, db_path=path))


def main():
    parser = argparse.ArgumentParser(description='榆桥社区朗读排练环回服务')
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--sample', action='store_true')
    parser.add_argument('--scene', nargs=2, action='append', default=[], metavar=('SCENE', 'MANUSCRIPT'))
    args = parser.parse_args()
    try:
        with serve(args.db, args.port, sample_path=_SAMPLE if args.sample else None, scenes=args.scene) as server:
            print(f'http://127.0.0.1:{server.server_port}', flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return
    except (ContractError, OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
