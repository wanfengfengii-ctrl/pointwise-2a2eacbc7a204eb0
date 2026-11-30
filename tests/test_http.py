import json
import sys
import unittest

from tests.support import HttpCase, hint_positions, starts


def emit_scenario(case_id, scenario_input, expected, actual, downstream_expected, downstream_actual, code_paths, oracle):
    print('POINTWISE_SCENARIO ' + json.dumps({
        'case_id': case_id,
        'input': scenario_input,
        'expected': expected,
        'actual': actual,
        'downstream_expected': downstream_expected,
        'downstream_actual': downstream_actual,
        'code_paths': code_paths,
        'oracle': oracle,
    }, ensure_ascii=False), flush=True)


class HttpTests(HttpCase):
    show_demo = False

    def test_sample_day(self):
        self.restart(sample=True)
        sample = self.current('river')
        lead_schedule = self.schedule('lead', manuscript='river')
        echo_schedule = self.schedule('echo', manuscript='river')
        self.assertEqual(starts(lead_schedule), [0, 5])
        self.assertEqual(starts(echo_schedule), [2])
        lead = self.issue(1, 'lead-first', scene='morning')
        echo = self.issue(1, 'echo-first', scene='morning', role='echo')
        self.assertEqual(starts(lead), [0, 5])
        self.assertEqual(starts(echo), [2])
        record = self.feedback(lead, 'coach-first')
        next_lead = self.issue(2, 'lead-next', scene='morning')
        next_echo = self.issue(2, 'echo-next', scene='morning', role='echo')
        self.assertEqual(starts(next_lead), [0, 6])
        self.assertEqual(starts(next_echo), [3])
        self.assertEqual(hint_positions(next_lead), [1])
        self.assertEqual(self.read_sheet(lead), lead)
        archive = self.close_room('sample-close', scene='morning')
        actual_ids = [lead['sheet_no'], echo['sheet_no'], next_lead['sheet_no'], next_echo['sheet_no']]
        pending_ids = [item['sheet_no'] for item in archive['pending']]
        coverage_ids = [item['sheet_no'] for item in archive['coverage']]
        self.assertEqual(coverage_ids, actual_ids)
        self.assertEqual(pending_ids, actual_ids[1:])
        self.assertEqual(archive['feedback'], [record])
        self.restart(sample=True)
        recovered = self.read_archive(archive)
        self.assertEqual(recovered, archive)
        self.assertEqual(self.receipt(record), record)
        if self.show_demo:
            emit_scenario(
                'V1.section_role_clock', sample['lines'], {'lead': [0, 5], 'echo': [2]},
                {'lead': starts(lead_schedule), 'echo': starts(echo_schedule)},
                {'lead': [0, 5], 'echo': [2]}, {'lead': starts(lead), 'echo': starts(echo)},
                ['app/manuscript/sample.py', 'app/timing/schedule.py', 'app/rehearsal/issue.py'],
                '拍长 2、3、1，无确认停顿，全稿起拍为 0、2、5，再按角色选行。',
            )
            emit_scenario(
                'V7.linked_coverage', {'issued_sheet_nos': actual_ids, 'feedback': record},
                actual_ids, coverage_ids, actual_ids[1:], [item['sheet_no'] for item in recovered['pending']],
                ['app/closeout/coverage.py', 'app/closeout/pending.py', 'app/closeout/closing.py', 'app/closeout/archive.py'],
                '从四张成功发出的单号中逐一核对原单出处，只第一张有回批，其余三张均待回批。',
            )

    def test_http_errors_and_preconditions(self):
        self.get('/missing', status=404, error='route_not_found')
        self.get('/sheets/999', status=404, error='sheet_not_found')
        self.get('/sheets/999/feedback', status=404, error='sheet_not_found')
        self.get('/feedback/999', status=404, error='feedback_not_found')
        self.request('POST', '/drafts', raw=b'{', status=400, error='invalid_json')
        self.request('POST', '/drafts', raw=b'{}', content_type='text/plain', status=415, error='invalid_content_type')
        self.post('/drafts', {'manuscript': 'script'}, status=400, error='invalid_fields')
        self.issue(1, 'absent', scene='empty-room', status=409, error='no_formal_release')
        self.issue(1, 'absent', scene='unknown', status=404, error='scene_not_found')
        self.get('/manuscripts/script/schedule?role=lead&role=echo', status=400, error='invalid_query')


if __name__ == '__main__':
    if sys.argv[1:] == ['--demo']:
        HttpTests.show_demo = True
        unittest.main(argv=[sys.argv[0], 'HttpTests.test_sample_day'], verbosity=2)
    else:
        unittest.main()
