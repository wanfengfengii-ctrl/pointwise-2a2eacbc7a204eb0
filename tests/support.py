import http.client
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from urllib.parse import urlencode

from app.rehearsal.http import serve


SAMPLE = Path(__file__).resolve().parents[1] / 'data' / 'sample.json'
SCENES = (
    ('room', 'script'), ('other-room', 'other'), ('empty-room', 'unfinished'),
    ('second-room', 'script'),
)


def line(text, beats, *, section='opening', role='lead', pause=None):
    return {'text': text, 'section': section, 'role': role, 'read_beats': beats, 'pause_beats': pause}


def insert(position, content):
    return {'op': 'insert', 'at': position, 'line': content}


def starts(record):
    return [row['start_beat'] for row in record['rows']]


def hint_positions(sheet):
    return [row['sheet_position'] for row in sheet['rows'] if row['hints']]


class HttpCase(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db_path = Path(directory.name) / 'rehearsal.sqlite3'
        self.server = None
        self.addCleanup(self.stop_server)
        self.restart()

    def stop_server(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join()
            self.server = None

    def restart(self, *, sample=False):
        self.stop_server()
        self.server = serve(self.db_path, 0, sample_path=SAMPLE if sample else None, scenes=SCENES)
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        self.thread.start()

    def request(self, method, path, body=None, *, status=200, error=None, raw=None, content_type='application/json'):
        payload = raw if raw is not None else (json.dumps(body).encode('utf-8') if body is not None else None)
        headers = {'Content-Type': content_type} if payload is not None else {}
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            connection.request(method, path, body=payload, headers=headers)
            response = connection.getresponse()
            data = response.read()
        finally:
            connection.close()
        self.assertEqual(response.status, status, (method, path, data))
        self.assertEqual(response.getheader('Content-Type'), 'application/json; charset=utf-8')
        result = json.loads(data)
        if error is not None:
            self.assertEqual(result['error'], error)
            self.assertTrue(result['message'])
        return result

    def get(self, path, **expect):
        return self.request('GET', path, **expect)

    def post(self, path, body, **expect):
        return self.request('POST', path, body, **expect)

    def draft(self, manuscript='script', base=None, roles=None, **expect):
        payload = {'manuscript': manuscript, 'base_version': base}
        if roles is not None:
            payload['roles'] = roles
        return self.post('/drafts', payload, **expect)

    def edit(self, draft, actions, **expect):
        return self.post(f"/drafts/{draft['draft_id']}/actions", {'actions': actions}, **expect)

    def publish(self, draft, **expect):
        return self.post(f"/drafts/{draft['draft_id']}/publish", {}, **expect)

    def make_release(self, lines, *, manuscript='script', roles=None):
        draft = self.draft(manuscript, roles=['lead'] if roles is None else roles)
        self.edit(draft, [insert(position, content) for position, content in enumerate(lines, 1)])
        return self.publish(draft)

    def revise(self, release, actions):
        draft = self.draft(release['manuscript'], base=release['version'])
        self.edit(draft, actions)
        return self.publish(draft)

    def current(self, manuscript='script', **expect):
        return self.get(f'/manuscripts/{manuscript}/releases/current', **expect)

    def schedule(self, role='lead', *, manuscript='script', version=None, **expect):
        params = {'role': role}
        if version is not None:
            params['version'] = version
        return self.get(f'/manuscripts/{manuscript}/schedule?{urlencode(params)}', **expect)

    def issue(self, round_no, request_id, *, scene='room', role='lead', **expect):
        return self.post('/sheets', {'scene': scene, 'round': round_no, 'role': role, 'request_id': request_id}, **expect)

    def feedback(self, sheet, request_id, *, position=1, pause=1, comment='停一下再接读', **expect):
        return self.post('/feedback', {
            'sheet_no': sheet['sheet_no'], 'request_id': request_id, 'position': position,
            'pause_beats': pause, 'comment': comment,
        }, **expect)

    def read_sheet(self, sheet):
        return self.get(f"/sheets/{sheet['sheet_no']}")

    def history(self, sheet):
        return self.get(f"/sheets/{sheet['sheet_no']}/feedback")['feedback']

    def receipt(self, record):
        return self.get(f"/feedback/{record['feedback_no']}")

    def close_room(self, request_id='closing', scene='room', **expect):
        return self.post('/closeouts', {'scene': scene, 'request_id': request_id}, **expect)

    def read_archive(self, archive):
        return self.get(f"/closeouts/{archive['archive_no']}")
