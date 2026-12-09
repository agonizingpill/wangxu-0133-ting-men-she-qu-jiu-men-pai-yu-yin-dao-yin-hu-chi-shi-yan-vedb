"""匿名家庭槽位的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class HouseholdsTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-household-slot', {'code': 'H-381', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-household-slot', {'code': 'H-381'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'H-381', 'device': 'K-2', 'household': 'HASH-51', 'neighborhood': 'east', 'consented': 1, 'valid_end': 600, 'preferred': 'slow'}
        payload['code'] = ' bad / internal '
        self.rejected('register-household-slot', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-household-slot')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-household-slot', {'code': 'H-381', 'device': 'K-2', 'household': 'HASH-51', 'neighborhood': 'east', 'consented': 1, 'valid_end': 600, 'preferred': 'slow'}, 'duplicate_code')
        history = self.call('revisions-household-slot', {'code': 'H-381'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'H-381')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-household-slot', {'code': 'H-381', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-household-slot', {'code': 'H-381'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-household-slot', {'code': 'H-381', 'if_revision': 1})
        self.assertNotIn('H-381', [row['code'] for row in self.call('browse-household-slot')['items']])
        changes = self.call('revisions-household-slot', {'code': 'H-381'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-household-slot', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-household-slot', {'device': 'K-2'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'H-381' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-household-slot', {'code': 'H-381', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-household-slot', {'code': 'H-381'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-household-slot', {'code': 'H-381', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-household-slot', {'code': 'H-381'})['revisions']), 1)

    def test_end_is_exclusive(self):
        result = self.call('eligible-household', {'code': 'H-381', 'at': 600})
        self.assertEqual(result['status'], 'expired')

    def test_unknown_household_no_personalization(self):
        result = self.call('eligible-household', {'code': 'H-x', 'at': 550})
        self.assertEqual(result['status'], 'baseline_only')
