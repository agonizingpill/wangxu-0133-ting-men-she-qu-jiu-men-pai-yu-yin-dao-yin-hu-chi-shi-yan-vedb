"""谜面契约：换展台不换分组、原收据幂等、滚动窗性能与熔断恢复。"""
import time
from hashlib import sha256

from runtime.storage import connect, transaction
from tests.setup_case import Scenario


class RiddleContractTests(Scenario):
    def revise_household(self, **changes):
        current = self.call('get-household-slot', {'code': 'H-381'})
        body = {key: current[key] for key in (
            'device', 'household', 'neighborhood', 'consented', 'valid_end', 'preferred')}
        body.update({'code': 'H-381', 'if_revision': current['revision']}, **changes)
        return self.call('revise-household-slot', body)

    def guide(self, at=500):
        return self.call('choose-direction-guide',
                         {'owner': 'H-381', 'at': at, 'slot': 'entry-audio'})

    def test_same_household_booth_switch_keeps_treatment_and_receipt(self):
        first = self.guide()
        self.assertEqual(first['arm'], 'treatment')
        self.revise_household(device='K-9')
        again = self.guide()
        # 同一户只换展台：试验音与原收据都不变，不回退基线。
        self.assertEqual(again['arm'], 'treatment')
        self.assertEqual(again['asset'], first['asset'])
        self.assertEqual(again['receipt'], first['receipt'])

    def test_five_booth_moves_still_serve_one_receipt(self):
        first = self.guide()
        for round_no in range(5):
            self.revise_household(device=f'K-{10 + round_no}')
            served = self.guide()
            self.assertEqual(served['receipt'], first['receipt'])
            self.assertEqual(served['arm'], 'treatment')
        listed = self.call('browse-assignment', {'slot': 'entry-audio'})
        self.assertEqual(len(listed['items']), 1)

    def test_consent_revision_still_falls_back_to_baseline(self):
        self.guide()
        self.revise_household(consented=0)
        result = self.guide()
        self.assertEqual(result, {'status': 'static_sign', 'reason': 'baseline_only'})

    def test_retry_with_same_receipt_key_does_not_re_enroll(self):
        from runtime.dispatch import invoke
        key = 'household-H-381-entry-audio'
        payload = {'owner': 'H-381', 'at': 500, 'slot': 'entry-audio'}
        first = self.call('choose-direction-guide', payload, role='operator')
        second = invoke('choose-direction-guide', payload, 'operator', self.path, key)
        third = invoke('choose-direction-guide', payload, 'operator', self.path, key)
        self.assertEqual(second, third)
        self.assertEqual(second['receipt'], first['receipt'])
        with connect(self.path) as conn:
            self.assertEqual(
                conn.execute("SELECT count(*) FROM assignments WHERE slot='entry-audio'").fetchone()[0], 1)
            self.assertEqual(
                conn.execute("SELECT count(*) FROM service_replies WHERE request_key=?", (key,)).fetchone()[0], 1)

    def test_same_key_with_different_body_is_rejected(self):
        from runtime.dispatch import invoke
        from runtime.errors import BusinessError
        invoke('choose-direction-guide',
               {'owner': 'H-381', 'at': 500, 'slot': 'entry-audio'}, 'operator', self.path, 'k')
        with self.assertRaises(BusinessError) as raised:
            invoke('choose-direction-guide',
                   {'owner': 'H-381', 'at': 501, 'slot': 'entry-audio'}, 'operator', self.path, 'k')
        self.assertEqual(raised.exception.code, 'business_rule')

    def _load_window_reports(self, total=1024):
        with transaction(self.path) as conn:
            for i in range(total):
                conn.execute(
                    "INSERT INTO playlist_health(code,experiment,window_end,attempts,errors,"
                    "reporter,device) VALUES(?,?,?,?,?,?,?)",
                    (f'BULK-{i:04d}', 'ARCH-2', 450 + (i % 50), 1, 0, 'r', f'DEV-{i % 64:03d}'))

    def test_window_collapses_to_latest_report_per_device(self):
        self._load_window_reports()
        result = self.call('check-playback-fuse', {'experiment': 'ARCH-2', 'at': 500})
        # 1024 条上报来自 64 个 DEV 设备，加上种子里设备 K-2 的 CNT-1，共 65 个设备键；
        # 同一设备只保留窗口内最新一条。尝试数 = 64*1 + CNT-1 的 3 次。
        self.assertEqual(result['attempts'], 67)
        self.assertEqual(result['failures'], 3)

    def test_fuse_query_with_1024_reports_meets_latency_budget(self):
        self._load_window_reports()
        with connect(self.path) as conn:
            conn.execute('SELECT count(*) FROM playlist_health').fetchone()  # warm cache
            timings = []
            for _ in range(40):
                start = time.perf_counter()
                conn.execute(
                    "SELECT * FROM playlist_health WHERE experiment=? AND withdrawn=0 "
                    "AND window_end BETWEEN ? AND ?", ('ARCH-2', 440, 500)).fetchall()
                timings.append((time.perf_counter() - start) * 1000)
        self.assertGreaterEqual(sum(ms <= 8 for ms in timings), 38)

    def test_late_fault_trips_fuse_and_recovery_returns_original_clip(self):
        initial = self.guide()
        self.call('register-playback-counter', {
            'code': 'LATE-1', 'experiment': 'ARCH-2', 'window_end': 500,
            'attempts': 40, 'errors': 30, 'reporter': 'south-poll', 'device': 'K-2'})
        fused = self.guide()
        self.assertEqual(fused['fuse'], 'open_fuse')
        self.assertEqual(fused['arm'], 'base')
        self.assertEqual(fused['asset'], 'hall-east-slow.ogg')
        # 故障出窗（窗口 501..561 不再包含 window_end=500）后凭原收据领回所选试验段。
        recovered = self.guide(at=561)
        self.assertEqual(recovered['receipt'], initial['receipt'])
        self.assertEqual(recovered['arm'], 'treatment')
        self.assertEqual(recovered['asset'], initial['asset'])
        with connect(self.path) as conn:
            rows_in_group = conn.execute(
                "SELECT count(*) FROM assignments WHERE owner='H-381' AND slot='entry-audio'").fetchone()[0]
        self.assertEqual(rows_in_group, 1)

    def test_receipt_identifier_is_stable_for_owner_and_slot(self):
        expected = sha256('H-381|entry-audio'.encode()).hexdigest()[:32]
        self.assertEqual(self.guide()['receipt'], expected)
