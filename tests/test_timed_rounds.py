"""弹性试排：开办、查轮、试排回批、领单与闭场的合同回归。"""

from tests.support import HttpCase, line, starts
from tests.timed_round_fixture import seed_room


class TimedRoundTests(HttpCase):
    def open_timed(self, scene='room', round_no=2, version=1, anchors=(4,), elastic=None, **expect):
        payload = {
            'scene': scene, 'round': round_no, 'version': version, 'anchors': list(anchors),
            'elastic': {'2': [1, 3], '3': [1, 3]} if elastic is None else elastic,
        }
        return self.post('/timed-rounds', payload, **expect)

    def timed_pause(self, sheet_no, position, request_id, pause, scene='room', round_no=2, **expect):
        return self.post(f'/timed-rounds/{scene}/{round_no}/pauses', {
            'sheet_no': sheet_no, 'position': position, 'request_id': request_id, 'pause_beats': pause,
        }, **expect)

    def timed_round(self, scene='room', round_no=2, **expect):
        return self.get(f'/timed-rounds/{scene}/{round_no}', **expect)

    def test_open_query_and_role_sheets_commit_starts(self):
        release, warmup = seed_room(self)
        opened = self.open_timed()
        self.assertEqual((opened['scene'], opened['round'], opened['version']), ('room', 2, release['version']))
        self.assertTrue(opened['policy'])
        self.assertEqual(starts(opened), [0, 1, 4, 7])
        self.assertEqual([row['pause_beats'] for row in opened['rows']], [None, 2, 2, None])
        self.assertEqual(opened['pauses'], [])
        self.assertEqual(opened['fixed_starts'], [
            {'position': 4, 'start_beat': 7, 'anchor': True, 'sheet_no': None},
        ])
        self.assertEqual(self.timed_round(), opened)
        receipt = self.timed_pause(warmup['sheet_no'], 1, 'pause-one', 1)
        self.assertEqual(receipt, {
            'scene': 'room', 'round': 2, 'version': 1, 'request_id': 'pause-one', 'pause_beats': 1,
            'source': {'sheet_no': warmup['sheet_no'], 'sheet_position': 1, 'release_position': 1},
        })
        planned = self.timed_round()
        self.assertEqual(starts(planned), [0, 2, 5, 7])
        self.assertEqual([row['pause_beats'] for row in planned['rows']], [1, 2, 1, None])
        self.assertEqual(planned['pauses'], [receipt])
        echo = self.issue(2, 'echo-timed', role='echo')
        cue = self.issue(2, 'cue-timed', role='cue')
        self.assertEqual((echo['version'], cue['version']), (1, 1))
        self.assertEqual(starts(echo), [5])
        self.assertEqual(starts(cue), [7])
        self.assertEqual(echo['rows'][0]['pause_beats'], 1)
        self.assertEqual(echo['rows'][0]['hints'], [])
        queried = self.timed_round()
        self.assertEqual(queried['fixed_starts'], [
            {'position': 3, 'start_beat': 5, 'anchor': False, 'sheet_no': echo['sheet_no']},
            {'position': 4, 'start_beat': 7, 'anchor': True, 'sheet_no': cue['sheet_no']},
        ])
        self.assertEqual(self.issue(2, 'echo-timed', role='echo'), echo)
        self.assertEqual(self.read_sheet(echo), echo)
        self.restart()
        self.assertEqual(self.timed_round(), queried)
        self.assertEqual(self.timed_pause(warmup['sheet_no'], 1, 'pause-one', 1), receipt)
        self.assertEqual(self.read_sheet(cue), cue)

    def test_replacement_accepted_and_old_receipt_reclaimable(self):
        _, warmup = seed_room(self)
        self.open_timed()
        first = self.timed_pause(warmup['sheet_no'], 1, 'pause-one', 1)
        echo = self.issue(2, 'echo-timed', role='echo')
        self.issue(2, 'cue-timed', role='cue')
        self.assertEqual(starts(echo), [5])
        replaced = self.timed_pause(warmup['sheet_no'], 1, 'pause-two', 2)
        self.assertEqual(replaced['pause_beats'], 2)
        self.assertEqual(replaced['source'], first['source'])
        planned = self.timed_round()
        self.assertEqual(starts(planned), [0, 3, 5, 7])
        self.assertEqual([row['pause_beats'] for row in planned['rows']], [2, 1, 1, None])
        self.assertEqual(planned['pauses'], [replaced])
        lead = self.issue(2, 'lead-timed')
        self.assertEqual(starts(lead), [0, 3])
        self.assertEqual(starts(self.issue(2, 'echo-again', role='echo')), [5])
        self.assertEqual(starts(self.issue(2, 'cue-again', role='cue')), [7])
        self.assertEqual(self.timed_pause(warmup['sheet_no'], 1, 'pause-one', 1), first)
        self.timed_pause(warmup['sheet_no'], 1, 'pause-one', 2, status=409, error='timed_pause_request_conflict')
        self.assertEqual(self.timed_round()['pauses'], [replaced])

    def test_unsolvable_pause_keeps_table_and_receipts(self):
        _, warmup = seed_room(self)
        self.open_timed()
        self.timed_pause(warmup['sheet_no'], 1, 'pause-one', 1)
        echo = self.issue(2, 'echo-timed', role='echo')
        before = self.timed_round()
        for pause in (3, 4):
            with self.subTest(pause=pause):
                self.timed_pause(
                    warmup['sheet_no'], 1, f'pause-{pause}', pause, status=409, error='timed_pause_unsolvable')
        after = self.timed_round()
        self.assertEqual(after, before)
        self.assertEqual(self.read_sheet(echo), echo)
        self.assertEqual([entry['request_id'] for entry in after['pauses']], ['pause-one'])

    def test_second_documented_scenario(self):
        self.make_release([
            line('A', 1, role='lead'),
            line('E', 1, role='echo', pause=2),
            line('X', 1, role='lead', pause=2),
            line('Z', 1, role='cue'),
        ], manuscript='other', roles=['lead', 'echo', 'cue'])
        warmup = self.issue(1, 'timed-warmup', scene='other-room')
        self.assertEqual(starts(warmup), [0, 4])
        opened = self.open_timed(scene='other-room', elastic={'2': [1, 3]})
        self.assertEqual(starts(opened), [0, 1, 4, 7])
        echo = self.issue(2, 'echo-timed', scene='other-room', role='echo')
        self.assertEqual(starts(echo), [1])
        self.assertEqual(echo['rows'][0]['pause_beats'], 2)
        receipt = self.timed_pause(warmup['sheet_no'], 2, 'pause-x', 3, scene='other-room')
        self.assertEqual(receipt['source']['release_position'], 3)
        planned = self.timed_round(scene='other-room')
        self.assertEqual(starts(planned), [0, 1, 3, 7])
        self.assertEqual([row['pause_beats'] for row in planned['rows']], [None, 1, 3, None])
        self.assertEqual(planned['fixed_starts'], [
            {'position': 2, 'start_beat': 1, 'anchor': False, 'sheet_no': echo['sheet_no']},
            {'position': 4, 'start_beat': 7, 'anchor': True, 'sheet_no': None},
        ])
        self.assertEqual(self.read_sheet(echo), echo)
        followup = self.issue(2, 'echo-followup', scene='other-room', role='echo')
        self.assertEqual(starts(followup), [1])
        self.assertEqual(followup['rows'][0]['pause_beats'], 1)

    def test_opening_validation_and_conflicts(self):
        release, warmup = seed_room(self)
        self.open_timed(round_no=9, version=99, status=404, error='release_not_found')
        self.open_timed(scene='unknown', status=404, error='scene_not_found')
        self.open_timed(round_no=1, status=409, error='round_has_issued_sheets')
        for anchors in ([], [5], [1, 1], ['4'], [True]):
            with self.subTest(anchors=anchors):
                self.open_timed(anchors=anchors, status=400, error='invalid_anchors')
        for elastic in ([], {'1': [1, 3]}, {'2': [3, 1]}, {'2': [0, 2]}, {'2': [2, 5]},
                        {'x': [1, 3]}, {'9': [1, 3]}, {'2': [1]}, {'2': '13'}, {'2': [1, 3, 2]}):
            with self.subTest(elastic=elastic):
                self.open_timed(elastic=elastic, status=400, error='invalid_elastic')
        opened = self.open_timed()
        self.open_timed(status=409, error='timed_round_exists')
        self.assertEqual(self.timed_round(), opened)
        self.post('/timed-rounds', {'scene': 'room', 'round': 3, 'version': 1, 'anchors': [1]},
                  status=400, error='invalid_fields')
        self.close_room()
        self.open_timed(round_no=4, status=409, error='scene_closed')
        self.assertEqual(self.timed_round(), opened)
        self.assertEqual(release['version'], 1)
        self.assertEqual(self.read_sheet(warmup), warmup)

    def test_pause_source_and_input_validation(self):
        _, warmup = seed_room(self)
        foreign = self.issue(1, 'foreign-warmup', scene='second-room')
        later = self.issue(3, 'later-ordinary')
        self.open_timed()
        echo = self.issue(2, 'echo-timed', role='echo')
        self.timed_pause(999, 1, 'missing', 1, status=404, error='sheet_not_found')
        self.timed_pause(warmup['sheet_no'], 3, 'bounds', 1, status=400, error='sheet_position_out_of_bounds')
        for pause in (0, 5, None, '1', 1.5, True):
            with self.subTest(pause=pause):
                self.timed_pause(warmup['sheet_no'], 1, 'bad-pause', pause, status=400, error='invalid_pause_beats')
        self.timed_pause(foreign['sheet_no'], 1, 'foreign', 1, status=409, error='timed_source_scene_mismatch')
        self.timed_pause(later['sheet_no'], 1, 'later', 1, status=409, error='timed_source_round_mismatch')
        self.timed_pause(echo['sheet_no'], 1, 'timed-source', 1, status=409, error='timed_source_round_mismatch')
        self.timed_pause(warmup['sheet_no'], 2, 'elastic', 1, status=409, error='timed_target_elastic')
        self.post('/timed-rounds/room/9/pauses', {
            'sheet_no': warmup['sheet_no'], 'position': 1, 'request_id': 'no-round', 'pause_beats': 1,
        }, status=404, error='timed_round_not_found')
        self.get('/timed-rounds/room/9', status=404, error='timed_round_not_found')
        self.get('/timed-rounds/unknown/2', status=404, error='timed_round_not_found')
        self.assertEqual(self.timed_round()['pauses'], [])

    def test_pause_version_mismatch_and_pinned_release(self):
        release, warmup = seed_room(self)
        self.open_timed()
        self.timed_pause(warmup['sheet_no'], 1, 'pause-one', 1)
        revised = self.revise(release, [{'op': 'annotate', 'position': 2, 'changes': {'read_beats': 2}}])
        self.assertEqual(revised['version'], 2)
        planned = self.timed_round()
        self.assertEqual(planned['version'], 1)
        self.assertEqual(starts(planned), [0, 2, 5, 7])
        lead = self.issue(2, 'lead-timed')
        self.assertEqual(lead['version'], 1)
        self.assertEqual(starts(lead), [0, 2])
        ordinary = self.issue(3, 'ordinary-next')
        self.assertEqual(ordinary['version'], 2)
        self.timed_pause(ordinary['sheet_no'], 1, 'new-version', 1,
                         status=409, error='timed_source_version_mismatch')

    def test_ordinary_rounds_and_closeout_stay_ordinary(self):
        _, warmup = seed_room(self)
        self.open_timed()
        timed_receipt = self.timed_pause(warmup['sheet_no'], 1, 'pause-one', 1)
        echo = self.issue(2, 'echo-timed', role='echo')
        ordinary_receipt = self.feedback(warmup, 'coach-ordinary', pause=2)
        ordinary_echo = self.issue(3, 'echo-ordinary', role='echo')
        self.assertEqual(starts(ordinary_echo), [6])
        self.assertEqual(ordinary_echo['rows'][0]['pause_beats'], 2)
        planned = self.timed_round()
        self.assertEqual(starts(planned), [0, 2, 5, 7])
        self.assertEqual(planned['pauses'], [timed_receipt])
        archive = self.close_room()
        self.assertEqual(archive['feedback'], [ordinary_receipt])
        self.assertEqual(
            [item['sheet_no'] for item in archive['pending']],
            [echo['sheet_no'], ordinary_echo['sheet_no']],
        )
        self.assertEqual(self.timed_round(), planned)
        self.assertEqual(self.timed_pause(warmup['sheet_no'], 1, 'pause-one', 1), timed_receipt)
        self.timed_pause(warmup['sheet_no'], 1, 'closed-pause', 1, status=409, error='scene_closed')
        self.issue(2, 'closed-issue', role='cue', status=409, error='scene_closed')
        self.open_timed(round_no=4, status=409, error='scene_closed')
        self.restart()
        self.assertEqual(self.timed_round(), planned)
        self.assertEqual(self.timed_pause(warmup['sheet_no'], 1, 'pause-one', 1), timed_receipt)
        self.assertEqual(self.read_sheet(echo), echo)
        self.assertEqual(self.read_archive(archive), archive)

    def test_multiple_positions_keep_acceptance_order(self):
        _, warmup = seed_room(self)
        cue_warmup = self.issue(1, 'cue-warmup', role='cue')
        self.open_timed()
        first = self.timed_pause(warmup['sheet_no'], 1, 'pause-a', 1)
        trailing = self.timed_pause(cue_warmup['sheet_no'], 1, 'pause-z', 3)
        self.assertEqual(trailing['source']['release_position'], 4)
        planned = self.timed_round()
        self.assertEqual(planned['pauses'], [first, trailing])
        self.assertEqual([row['pause_beats'] for row in planned['rows']], [1, 2, 1, 3])
        self.assertEqual(starts(planned), [0, 2, 5, 7])
        self.feedback(warmup, 'ordinary-shared-namespace', pause=2)
        third = self.timed_pause(warmup['sheet_no'], 1, 'ordinary-shared-namespace', 1)
        self.assertEqual(self.timed_round()['pauses'], [trailing, third])

    def test_timed_sheet_role_validation(self):
        self.make_release([line('甲', 2, pause=2), line('乙', 3)], roles=['lead', 'echo'])
        self.open_timed(anchors=(2,), elastic={'1': [1, 3]})
        self.issue(2, 'no-such-role', role='chorus', status=404, error='role_not_found')
        self.issue(2, 'no-lines', role='echo', status=409, error='no_role_lines')
        lead = self.issue(2, 'lead-timed')
        self.assertEqual(starts(lead), [0, 4])
        self.assertEqual(self.timed_round()['fixed_starts'], [
            {'position': 1, 'start_beat': 0, 'anchor': False, 'sheet_no': lead['sheet_no']},
            {'position': 2, 'start_beat': 4, 'anchor': True, 'sheet_no': lead['sheet_no']},
        ])

    def test_anchor_on_first_line_and_cross_round_request_ids(self):
        _, warmup = seed_room(self)
        opened = self.open_timed(round_no=2, anchors=(1,), elastic={'2': [1, 3]})
        self.assertEqual(opened['fixed_starts'], [
            {'position': 1, 'start_beat': 0, 'anchor': True, 'sheet_no': None},
        ])
        self.open_timed(round_no=3, anchors=(4,), elastic={'2': [1, 3], '3': [1, 3]})
        receipt = self.timed_pause(warmup['sheet_no'], 1, 'shared-id', 1, round_no=2)
        self.assertEqual(receipt['round'], 2)
        self.timed_pause(warmup['sheet_no'], 1, 'shared-id', 1, round_no=3,
                         status=409, error='timed_pause_request_conflict')
        self.assertEqual(self.timed_round(round_no=2)['pauses'], [receipt])
        self.assertEqual(self.timed_round(round_no=3)['pauses'], [])

    def test_open_on_older_formal_version(self):
        release, warmup = seed_room(self)
        revised = self.revise(release, [{'op': 'annotate', 'position': 2, 'changes': {'read_beats': 2}}])
        self.assertEqual(starts(self.schedule('lead')), [0, 1])
        opened = self.open_timed(version=release['version'])
        self.assertEqual(opened['version'], 1)
        self.assertEqual(starts(opened), [0, 1, 4, 7])
        self.assertEqual(revised['version'], 2)
        lead = self.issue(2, 'lead-timed')
        self.assertEqual((lead['version'], starts(lead)), (1, [0, 1]))
        ordinary = self.issue(3, 'ordinary-current')
        self.assertEqual((ordinary['version'], starts(ordinary)), (2, [0, 1]))
        self.assertEqual(ordinary['rows'][1]['read_beats'], 2)
