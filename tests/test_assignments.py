"""查看分流收据的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class AssignmentsTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-assignment', {'code': 'PREVIOUS', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-assignment', {'code': 'PREVIOUS'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'PREVIOUS', 'slot': 'exit-audio', 'owner': 'H-381', 'experiment': 'ARCH-2', 'assigned': 'base', 'clip': 'VOX-S', 'experiment_seen': 1, 'consent_seen': 1}
        payload['code'] = ' bad / internal '
        self.rejected('register-assignment', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-assignment')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-assignment', {'code': 'PREVIOUS', 'slot': 'exit-audio', 'owner': 'H-381', 'experiment': 'ARCH-2', 'assigned': 'base', 'clip': 'VOX-S', 'experiment_seen': 1, 'consent_seen': 1}, 'duplicate_code')
        history = self.call('revisions-assignment', {'code': 'PREVIOUS'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'PREVIOUS')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-assignment', {'code': 'PREVIOUS', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-assignment', {'code': 'PREVIOUS'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-assignment', {'code': 'PREVIOUS', 'if_revision': 1})
        self.assertNotIn('PREVIOUS', [row['code'] for row in self.call('browse-assignment')['items']])
        changes = self.call('revisions-assignment', {'code': 'PREVIOUS'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-assignment', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-assignment', {'slot': 'exit-audio'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'PREVIOUS' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-assignment', {'code': 'PREVIOUS', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-assignment', {'code': 'PREVIOUS'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-assignment', {'code': 'PREVIOUS', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-assignment', {'code': 'PREVIOUS'})['revisions']), 1)

    def test_concurrent_requests_have_same_receipt(self):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=3) as pool:
            answers = list(pool.map(lambda _: self.call('choose-direction-guide', {'owner':'H-381','at':500,'slot':'entry-audio'}),range(6)))
        self.assertTrue(all(item == answers[0] for item in answers))
        listed = self.call('browse-assignment', {'slot':'entry-audio'})
        self.assertEqual(len(listed['items']), 1)

    def test_revoked_consent_takes_effect_on_existing_assignment(self):
        self.call('choose-direction-guide', {'owner':'H-381','at':500,'slot':'entry-audio'})
        self.call('revise-household-slot', {'code':'H-381','if_revision':1,'consented':0})
        result = self.call('choose-direction-guide', {'owner':'H-381','at':500,'slot':'entry-audio'})
        self.assertEqual(result, {'status':'static_sign','reason':'baseline_only'})

    def test_initial_assignment_sticky(self):
        result = self.call('choose-direction-guide', {'owner': 'H-381', 'at': 500, 'slot': 'entry-audio'})
        self.assertEqual(result['arm'], 'treatment')
        self.assertEqual(result['asset'], 'hall-east-test.ogg')
