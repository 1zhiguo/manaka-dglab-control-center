import unittest

from manaka_event_hud import build_packet as event_hud_packet
from manaka_events import DEFAULTS, EventEngine, EventState, is_home_stage, sanitize


class SanitizeTests(unittest.TestCase):
    def test_old_profiles_keep_the_shared_threshold_until_edited(self):
        legacy = sanitize({"failure_count": 7})
        self.assertEqual(legacy["trip_count"], 7)
        separate = sanitize({**legacy, "failure_count": 3})
        self.assertEqual((separate["failure_count"], separate["trip_count"]), (3, 7))
        self.assertEqual(sanitize({"trip_count": 120})["trip_count"], 99)
        self.assertEqual(sanitize({"trip_count": 0})["trip_count"], 1)
        self.assertEqual(sanitize({"trip_count": None})["trip_count"], DEFAULTS["trip_count"])

    def test_defaults_and_bounds(self):
        clean = sanitize({"rp_rate": -5, "rp_seconds": 0, "strength": 999, "ovc_level": "nope",
                          "failure_count": 0, "punish_seconds": 1000, "target_rp": -3})
        self.assertEqual(clean["rp_rate"], 0.0)
        self.assertEqual(clean["rp_seconds"], 1)
        self.assertEqual(clean["strength"], 100)
        self.assertEqual(clean["ovc_level"], DEFAULTS["ovc_level"])
        self.assertEqual(clean["failure_count"], 1)
        self.assertEqual(clean["punish_seconds"], 300)
        self.assertEqual(clean["target_rp"], 100)

    def test_unknown_payload_falls_back_to_defaults(self):
        self.assertEqual(sanitize(None), DEFAULTS)

    def test_home_rp_target_range_is_100_to_5000(self):
        self.assertEqual(sanitize({"target_rp": 0})["target_rp"], 100)
        self.assertEqual(sanitize({"target_rp": 99})["target_rp"], 100)
        self.assertEqual(sanitize({"target_rp": 1234})["target_rp"], 1234)
        self.assertEqual(sanitize({"target_rp": 99999})["target_rp"], 5000)
        self.assertEqual(DEFAULTS["target_rp"], 100)

    def test_home_stage_is_the_apartment_only(self):
        self.assertTrue(is_home_stage("Apart"))
        self.assertTrue(is_home_stage("apart"))
        self.assertFalse(is_home_stage("Residence"))   # 住宅区, the map outside
        self.assertFalse(is_home_stage("Suburbs"))     # unused legacy enum
        self.assertFalse(is_home_stage(""))
        self.assertFalse(is_home_stage(None))


class CanStopTests(unittest.TestCase):
    def engine(self, **overrides):
        settings = {**DEFAULTS, "can_stop": True, "rp_rate": 5.0, "rp_seconds": 3, "punish_seconds": 10}
        settings.update(overrides)
        return EventEngine(settings)

    def test_stall_accumulates_until_it_fires(self):
        engine = self.engine()
        now = 0.0
        # Flat RP: 1 RP per second, below the 5 RP/s threshold.
        for _ in range(80):
            now += 0.1
            state = engine.tick(now, rp=now * 1.0, game_over=False)
            if state.punishing:
                break
        self.assertTrue(state.punishing)
        self.assertEqual(state.reason, "can-stop")
        self.assertAlmostEqual(state.remaining, 10.0, delta=0.2)

    def test_healthy_rate_keeps_the_timer_at_zero(self):
        engine = self.engine()
        now = 0.0
        for _ in range(50):
            now += 0.1
            state = engine.tick(now, rp=now * 40.0, game_over=False)
        self.assertFalse(state.punishing)
        self.assertGreaterEqual(state.rp_rate, 5.0)
        self.assertEqual(state.rp_stall, 0.0)

    def test_rate_needs_a_window_before_it_counts(self):
        engine = self.engine()
        state = engine.tick(0.1, rp=0.0, game_over=False)
        self.assertIsNone(state.rp_rate)
        self.assertEqual(state.rp_stall, 0.0)

    def test_game_reported_rate_overrides_the_rp_delta(self):
        engine = self.engine(rp_rate=0.5, rp_seconds=30)
        now = 0.0
        for _ in range(10):
            now += 0.1
            state = engine.tick(now, rp=100.0, game_over=False, rate_hint=0.3)
        self.assertAlmostEqual(state.rp_rate, 0.3)
        self.assertGreater(state.rp_stall, 0.0)   # 0.3 < 0.5 -> it is stalled

    def test_punishment_expires(self):
        engine = self.engine(rp_seconds=1, punish_seconds=2)
        now = 0.0
        for _ in range(40):
            now += 0.1
            state = engine.tick(now, rp=0.0, game_over=False)
            if state.punishing:
                break
        self.assertTrue(state.punishing)
        now += 2.1
        state = engine.tick(now, rp=0.0, game_over=False)
        self.assertFalse(state.punishing)
        self.assertEqual(state.remaining, 0.0)

    def test_disabled_rule_never_fires(self):
        engine = self.engine(can_stop=False)
        now = 0.0
        for _ in range(200):
            now += 0.1
            state = engine.tick(now, rp=0.0, game_over=False)
        self.assertFalse(state.punishing)


class HomeTests(unittest.TestCase):
    """自宅 is the Apart stage; Residence is the 住宅区 map outside."""

    HOME = "Apart"
    OUTSIDE = "Residence"

    def engine(self, **overrides):
        settings = {**DEFAULTS, "can_stop": True, "rp_rate": 5.0, "rp_seconds": 3,
                    "punish_seconds": 10, "failure": True, "home_rp_check": True,
                    "target_rp": 100.0, "failure_count": 99}
        settings.update(overrides)
        return EventEngine(settings)

    def test_home_clears_the_countdown_and_restarts_after_leaving(self):
        engine = self.engine()
        now = 0.0
        for _ in range(20):
            now += 0.1
            state = engine.tick(now, rp=0.0, game_over=False, stage=self.OUTSIDE)
        self.assertGreater(state.rp_stall, 0.0)
        now += 0.1
        state = engine.tick(now, rp=0.0, game_over=False, stage=self.HOME)
        self.assertTrue(state.at_home)
        self.assertEqual(state.rp_stall, 0.0)
        # Back outside: the timer starts from zero again.
        for _ in range(5):
            now += 0.1
            state = engine.tick(now, rp=0.0, game_over=False, stage=self.OUTSIDE)
        self.assertLess(state.rp_stall, 1.0)

    def test_running_punishment_is_dropped_at_home(self):
        engine = self.engine(can_stop=True, rp_seconds=1, punish_seconds=10)
        now = 0.0
        for _ in range(20):
            now += 0.1
            state = engine.tick(now, rp=0.0, game_over=False, stage=self.OUTSIDE)
            if state.punishing:
                break
        self.assertTrue(state.punishing)
        now += 0.1
        state = engine.tick(now, rp=0.0, game_over=False, stage=self.HOME)
        self.assertFalse(state.punishing)
        self.assertEqual(state.remaining, 0.0)

    def test_residence_is_the_neighbourhood_not_home(self):
        engine = self.engine()
        now = 0.0
        for _ in range(20):
            now += 0.1
            state = engine.tick(now, rp=0.0, game_over=False, stage=self.OUTSIDE)
        self.assertFalse(state.at_home)
        self.assertGreater(state.rp_stall, 0.0)

    def test_single_trip_group_fires_on_the_way_back(self):
        engine = self.engine(target_rp=100.0, trip_count=1)
        now = 0.0
        # Leave home with 100 earned RP, only gain 4 while outside.
        earn = 100.0
        engine.tick(now, rp=earn, game_over=False, stage=self.HOME, earn_rp=earn)
        for _ in range(5):
            now += 0.1
            earn += 0.8
            state = engine.tick(now, rp=earn, game_over=False, stage=self.OUTSIDE, earn_rp=earn)
        self.assertTrue(state.outside)
        self.assertAlmostEqual(state.outside_earned, 4.0, delta=0.1)
        now += 0.1
        state = engine.tick(now, rp=earn, game_over=False, stage=self.HOME, earn_rp=earn)
        self.assertTrue(state.home_rp_failed)
        self.assertTrue(state.punishing)
        self.assertEqual(state.reason, "home")
        self.assertEqual(state.failures, 0)

    def test_two_return_total_and_immediate_reset_at_settlement(self):
        for second, failed in ((20, True), (60, True), (60.001, False), (150, False)):
            with self.subTest(second=second):
                engine = self.engine(trip_count=2, can_stop=False)
                for i, (stage, rp) in enumerate(((self.HOME, 0), (self.OUTSIDE, 40),
                                                 (self.HOME, 40), (self.HOME, 0),
                                                 (self.OUTSIDE, second), (self.HOME, second))):
                    state = engine.tick(i, rp, False, stage=stage, earn_rp=rp)
                    if i in (2, 3, 4):
                        self.assertEqual((state.returns, state.group_earned), (1, 40))
                        self.assertFalse(state.punishing)
                self.assertEqual((state.returns, state.group_earned), (0, 0))
                self.assertAlmostEqual(state.settled_rp, 40 + second)
                self.assertEqual(state.home_rp_failed, failed)
                self.assertEqual(state.punishing, failed)
                engine.tick(20, 0, False, stage=self.HOME, earn_rp=0)
                engine.tick(21, 7, False, stage=self.OUTSIDE, earn_rp=7)
                s = engine.tick(22, 0, False, stage=self.HOME, earn_rp=0)
                self.assertEqual((s.returns, s.group_earned), (1, 7))
                self.assertIsNone(s.settled_rp)

    def test_meeting_the_target_does_not_count(self):
        engine = self.engine(target_rp=100.0)
        now = 0.0
        earn = 0.0
        engine.tick(now, rp=earn, game_over=False, stage=self.HOME, earn_rp=earn)
        for _ in range(10):
            now += 0.1
            earn += 20.0
            engine.tick(now, rp=earn, game_over=False, stage=self.OUTSIDE, earn_rp=earn)
        now += 0.1
        state = engine.tick(now, rp=earn, game_over=False, stage=self.HOME, earn_rp=earn)
        self.assertFalse(state.home_rp_failed)
        self.assertEqual(state.failures, 0)
        self.assertFalse(state.punishing)

    def test_trip_started_mid_session_does_not_count(self):
        # Control center restarted while the player was already outside: the
        # earned counter has no home baseline, so coming back must not punish.
        engine = self.engine(target_rp=100.0, failure_count=99)
        now = 0.0
        earn = 500.0
        for _ in range(4):
            now += 0.1
            earn += 0.5
            engine.tick(now, rp=earn, game_over=False, stage=self.OUTSIDE, earn_rp=earn)
        now += 0.1
        state = engine.tick(now, rp=earn, game_over=False, stage=self.HOME, earn_rp=earn)
        self.assertFalse(state.home_rp_failed)
        self.assertEqual(state.failures, 0)
        self.assertFalse(state.punishing)

    def test_each_trip_starts_from_zero(self):
        engine = self.engine(target_rp=100.0, failure_count=99)
        now = 0.0
        earn = 0.0
        engine.tick(now, rp=earn, game_over=False, stage=self.HOME, earn_rp=earn)
        for _ in range(5):
            now += 0.1
            earn += 4.0
            engine.tick(now, rp=earn, game_over=False, stage=self.OUTSIDE, earn_rp=earn)
        now += 0.1
        engine.tick(now, rp=earn, game_over=False, stage=self.HOME, earn_rp=earn)
        # Second trip: the counter starts again instead of keeping 20 RP.
        for _ in range(2):
            now += 0.1
            earn += 1.0
            state = engine.tick(now, rp=earn, game_over=False, stage=self.OUTSIDE, earn_rp=earn)
        self.assertAlmostEqual(state.outside_earned, 2.0, delta=0.1)

    def test_home_check_can_be_disabled(self):
        engine = self.engine(target_rp=100.0, home_rp_check=False)
        now = 0.0
        earn = 0.0
        now += 0.1
        engine.tick(now, rp=earn, game_over=False, stage=self.OUTSIDE, earn_rp=earn)
        now += 0.1
        state = engine.tick(now, rp=earn, game_over=False, stage=self.HOME, earn_rp=earn)
        self.assertFalse(state.home_rp_failed)
        self.assertEqual(state.failures, 0)


class FailureTests(unittest.TestCase):
    def test_overlap_changes_cause_without_extending_or_replaying(self):
        engine = EventEngine({"failure": True, "failure_count": 1, "trip_count": 1,
                              "can_stop": True, "rp_seconds": 1, "punish_seconds": 3})
        engine.tick(0, 0, False, stage="Apart", earn_rp=0)
        for t in (.5, 1):
            engine.tick(t, 0, False, stage="Residence", earn_rp=0, rate_hint=0)
        self.assertEqual(engine.state.reason, "can-stop")
        for t, stage, alert, cause in ((1.5, "Residence", 1, "failure"),
                                       (2, "Residence", 0, ""),
                                       (2.5, "Residence", 1, "failure"),
                                       (3, "Apart", 0, "home")):
            s = engine.tick(t, 0, False, stage=stage, earn_rp=0, alert=alert)
            self.assertEqual(s.merged_reason, cause)
            self.assertEqual(s.reason, cause or "failure")
            self.assertEqual(s.remaining, 4 - t)
            self.assertEqual(s.failures, 0)
        for t in (4, 5):
            s = engine.tick(t, 0, False, stage="Apart", earn_rp=0)
            self.assertFalse(s.punishing)
            self.assertEqual((s.reason, s.merged_reason), ("", ""))

    def test_disabling_home_check_cancels_its_timer_but_preserves_failures(self):
        engine = EventEngine({"failure": True, "failure_count": 2, "trip_count": 1})
        engine.tick(0, 0, False, stage="Apart", earn_rp=0)
        engine.tick(1, 0, False, stage="Residence", alert=1, earn_rp=5)
        engine.tick(2, 0, False, stage="Apart", earn_rp=5)
        self.assertEqual(engine.state.reason, "home")
        engine.configure({**engine.settings, "home_rp_check": False})
        self.assertFalse(engine.state.punishing)
        s = engine.tick(3, 0, False, stage="Apart", earn_rp=5)
        self.assertEqual((s.remaining, s.reason, s.failures), (0, "", 1))

    def test_changing_one_threshold_preserves_other_progress(self):
        engine = EventEngine({"failure": True, "failure_count": 3, "trip_count": 2})
        engine.tick(0, 0, False, stage="Apart", earn_rp=0)
        engine.tick(1, 0, False, stage="Residence", alert=1, earn_rp=5)
        engine.tick(2, 0, False, stage="Apart", earn_rp=5)
        self.assertEqual((engine.state.returns, engine.state.failures), (1, 1))
        engine.configure({**engine.settings, "failure_count": 4})
        self.assertEqual((engine.state.returns, engine.state.group_earned), (1, 5))
        engine.tick(3, 0, False, stage="Residence", alert=1, earn_rp=8)
        engine.configure({**engine.settings, "trip_count": 5})
        self.assertEqual((engine.state.returns, engine.state.failures), (0, 1))

    def test_failure_threshold_fires_on_reaching_it(self):
        engine = EventEngine({**DEFAULTS, "failure": True, "failure_count": 3, "punish_seconds": 5})
        now = 0.0
        for _ in range(2):
            now += 1.0
            state = engine.tick(now, rp=0, game_over=True)
            now += 1.0
            state = engine.tick(now, rp=0, game_over=False)
        self.assertFalse(state.punishing)
        self.assertEqual(state.failures, 2)
        # The third failure reaches the threshold: punish and clear the counter.
        now += 1.0
        state = engine.tick(now, rp=0, game_over=True)
        self.assertTrue(state.punishing)
        self.assertEqual(state.reason, "failure")
        self.assertEqual(state.failures, 0)

    def test_holding_game_over_does_not_recount(self):
        engine = EventEngine({**DEFAULTS, "failure": True, "failure_count": 1,
                              "punish_seconds": 30})
        now = 0.0
        for _ in range(10):
            now += 0.1
            engine.tick(now, rp=0, game_over=True)
        # One rising edge: the punishment fires once and the counter is zeroed,
        # even though game_over stays true for every packet.
        self.assertTrue(engine.state.punishing)
        self.assertEqual(engine.state.failures, 0)
        self.assertAlmostEqual(engine.state.remaining, 29.0, delta=0.3)

    def test_full_npc_alert_counts_as_a_failure(self):
        engine = EventEngine({**DEFAULTS, "failure": True, "failure_count": 1, "punish_seconds": 5})
        now = 0.0
        for _ in range(6):
            now += 0.5
            engine.tick(now, rp=0, game_over=False, alert=0.2)
        self.assertEqual(engine.state.failures, 0)
        # Gauge fills up once: one failure, which already reaches the threshold.
        now += 0.5
        state = engine.tick(now, rp=0, game_over=False, alert=1.0)
        self.assertTrue(state.punishing)
        self.assertEqual(state.reason, "failure")
        self.assertEqual(state.failures, 0)
        # It has to drop below the clear threshold and fill again to recount.
        now += 0.5
        engine.tick(now, rp=0, game_over=False, alert=0.1)
        now += 0.5
        state = engine.tick(now, rp=0, game_over=False, alert=1.0)
        self.assertEqual(state.failures, 0)

    def test_rate_still_reports_while_paused(self):
        engine = EventEngine({**DEFAULTS, "can_stop": True})
        now = 0.0
        for _ in range(12):
            now += 0.1
            state = engine.tick(now, rp=0.0, game_over=False, active=False)
        self.assertIsNotNone(state.rp_rate)
        self.assertEqual(state.rp_stall, 0.0)


class FailureResetTests(unittest.TestCase):
    """The counter must go back to 0 the moment a punishment fires."""

    def test_reaching_the_threshold_clears_the_counter(self):
        engine = EventEngine({**DEFAULTS, "failure": True, "failure_count": 3,
                              "punish_seconds": 30})
        now = 0.0
        for _ in range(2):
            now += 1
            engine.tick(now, rp=0, game_over=True)
            now += 1
            engine.tick(now, rp=0, game_over=False)
        self.assertEqual(engine.state.failures, 2)
        now += 1
        state = engine.tick(now, rp=0, game_over=True)
        self.assertTrue(state.punishing)
        self.assertEqual(state.failures, 0)

    def test_first_return_does_not_clear_unrelated_failure_count(self):
        settings = {**DEFAULTS, "failure": True, "failure_count": 3,
                    "home_rp_check": True, "target_rp": 100, "punish_seconds": 30}
        engine = EventEngine(settings)
        now = 0.0
        earn = 0.0
        engine.tick(now, rp=earn, game_over=False, stage="Apart", earn_rp=earn)
        # Two ordinary failures first.
        for _ in range(2):
            now += 1
            engine.tick(now, rp=earn, game_over=True, stage="Residence", earn_rp=earn)
            now += 1
            engine.tick(now, rp=earn, game_over=False, stage="Residence", earn_rp=earn)
        self.assertEqual(engine.state.failures, 2)
        # Completing one trip advances only the return count.
        now += 0.1
        engine.tick(now, rp=earn, game_over=False, stage="Residence", earn_rp=earn)
        now += 0.1
        state = engine.tick(now, rp=earn, game_over=False, stage="Apart", earn_rp=earn)
        self.assertFalse(state.home_rp_failed)
        self.assertFalse(state.punishing)
        self.assertEqual(state.returns, 1)
        self.assertEqual(state.failures, 2)

    def test_meta_reports_remaining_failures_with_reaching_semantics(self):
        engine = EventEngine({**DEFAULTS, "failure": True, "failure_count": 3,
                              "home_rp_check": False})
        state = EventState(failures=1)
        packet = event_hud_packet(1, {**DEFAULTS, "failure": True, "failure_count": 3,
                                      "home_rp_check": False}, state, True)
        self.assertIn("再失败 2 次触发", packet.split("|")[10])


class EventHudPacketTests(unittest.TestCase):
    def settings(self, **overrides):
        settings = {**DEFAULTS, "can_stop": True, "failure": True, "rp_rate": 0.2,
                    "rp_seconds": 10, "failure_count": 3, "home_rp_check": True,
                    "target_rp": 100.0}
        settings.update(overrides)
        return settings

    def state(self, **overrides):
        state = EventState(rp_rate=0.31, rp_stall=4.0, failures=1, outside=True,
                           outside_earned=2.0, target_rp=100.0)
        for key, value in overrides.items():
            setattr(state, key, value)
        return state

    def parts(self, packet):
        fields = packet.split("|")
        self.assertEqual(fields[-1], "END")
        self.assertEqual(len(fields), 14)
        return fields

    def test_two_boxes_show_independent_progress(self):
        packet = event_hud_packet(7, self.settings(), self.state(), True)
        f = self.parts(packet)
        self.assertEqual(f[0], "MANAKA_EVENT_V1")
        self.assertEqual(f[1], "7")
        self.assertEqual(f[2], "1")
        self.assertEqual(f[5], "不刷RP就会死")
        self.assertEqual(f[8], "失败惩罚 1/3")
        self.assertEqual(f[6], "0.31 RP/s")
        self.assertIn("阈值 0.20", f[7])
        self.assertIn("距触发 6秒", f[7])
        self.assertEqual(f[9], "回家 0/2")
        self.assertIn("累计 2.0/100", f[10])
        self.assertEqual(f[11], "6.0")
        self.assertEqual(f[12], "1")       # six seconds left -> urgent

    def test_only_failure_on_leaves_the_left_box_empty(self):
        packet = event_hud_packet(1, self.settings(can_stop=False), self.state(), True)
        f = self.parts(packet)
        self.assertEqual(f[5], "")
        self.assertEqual(f[6], "")
        self.assertEqual(f[7], "")
        self.assertEqual(f[8], "失败惩罚 1/3")

    def test_only_can_stop_on_leaves_the_right_box_empty(self):
        packet = event_hud_packet(1, self.settings(failure=False), self.state(), True)
        f = self.parts(packet)
        self.assertEqual(f[8], "")
        self.assertEqual(f[9], "")

    def test_home_hides_the_countdown(self):
        packet = event_hud_packet(1, self.settings(), self.state(at_home=True, outside=False,
                                                                returns=1, group_earned=4.0), True)
        f = self.parts(packet)
        self.assertEqual(f[6], "在自宅")
        self.assertEqual(f[7], "不计时")
        self.assertEqual(f[11], "-1.0")
        self.assertEqual(f[12], "0")
        self.assertEqual(f[9], "回家 1/2")
        self.assertIn("累计 4.0/100", f[10])

    def test_urgent_switches_to_the_countdown_owner(self):
        punishing = self.state(punishing=True, remaining=8.0, reason="failure", rp_stall=0.0)
        f = self.parts(event_hud_packet(1, self.settings(), punishing, True))
        self.assertEqual(f[3], "1")
        self.assertEqual(f[4], "8")
        self.assertEqual(f[12], "0")           # 失败惩罚 has no countdown to flag
        self.assertEqual(f[6], "0.31 RP/s")    # the rate box keeps its value
        self.assertNotIn("秒", f[10])
        self.assertIn("惩罚中", f[10])
        self.assertNotIn("惩罚中", f[7])

    def test_low_rate_does_not_mark_failure_box_or_show_prior_trip(self):
        state = self.state(punishing=True, reason="can-stop", remaining=2, last_trip_earned=90)
        f = self.parts(event_hud_packet(1, self.settings(), state, True))
        self.assertEqual(f[7], "惩罚中")
        self.assertEqual(f[9:11], ["回家 0/2", "累计 2.0/100 RP"])
        self.assertNotIn("惩罚中", f[10])

    def test_game_resets_session_earnings_on_departure(self):
        engine = EventEngine(self.settings())
        engine.tick(0, 0, False, stage="Apart", earn_rp=.053)
        engine.tick(.1, 0, False, stage="Residence", earn_rp=0)
        engine.tick(.2, 0, False, stage="Residence", earn_rp=100)
        state = engine.tick(.3, 0, False, stage="Apart", earn_rp=100)
        self.assertFalse(state.home_rp_failed)
        self.assertEqual(state.last_trip_earned, 100)

    def test_no_urgent_when_nothing_is_close(self):
        calm = self.state(rp_stall=1.0)
        f = self.parts(event_hud_packet(1, self.settings(rp_seconds=60), calm, True))
        self.assertEqual(f[12], "0")

    def test_hidden_packet_still_has_a_full_layout(self):
        packet = event_hud_packet(3, self.settings(), self.state(), False)
        f = self.parts(packet)
        self.assertEqual(f[2], "0")

    def test_v2_timing_is_explicit_and_last_fraction_never_displays_zero(self):
        for reason in ("failure", "home", "can-stop"):
            s = self.state(punishing=True, remaining=.125, reason=reason)
            f = event_hud_packet(8, self.settings(), s, True, protocol=2).split("|")
            self.assertEqual((len(f), f[0], f[4]), (19, "MANAKA_EVENT_V2", "1"))
            self.assertEqual(f[13:16], [reason, "125", "10000"])
            self.assertEqual(f[16:], ["400", "20", "END"])
            for visible, active in [(False, True), (True, False)]:
                muted = event_hud_packet(9, self.settings(), s, visible, protocol=2, active=active)
                self.assertEqual(muted.split("|")[13:15], ["none", "0"])

    def test_v2_group_progress_is_bounded_and_v1_is_unchanged(self):
        s = self.state(group_earned=80.0, outside_earned=35.0)
        v1 = event_hud_packet(1, self.settings(), s, True)
        self.assertEqual(len(v1.split("|")), 14)
        self.assertTrue(v1.startswith("MANAKA_EVENT_V1|"))
        f = event_hud_packet(2, self.settings(), s, True, protocol=2).split("|")
        self.assertEqual(f[17], "1000")


if __name__ == "__main__":
    unittest.main()
