"""Focused functional tests of the historical reconstruction and dated-data gates."""
import unittest
from copy import deepcopy
from predictions_v0445 import forecast,score,batch,read_data,verify_report

class TestHistoricalReplay(unittest.TestCase):
    def setUp(self):self.d=read_data()
    def test_six_months(self):
        r=batch(self.d);self.assertEqual(r["summary"]["months_scored"],6)
        self.assertAlmostEqual(r["summary"]["proxy_mae"],1.150778642936596)
        self.assertAlmostEqual(r["summary"]["baseline_mae"],3.296180941787171)
        self.assertEqual(r["summary"]["proxy_wins"],5)
    def test_cutoff_baseline_lag(self):
        r=forecast("2023-12",data=self.d);self.assertEqual(r["baseline_observation"]["period_start"],"2023-10-01")
        self.assertEqual(r["proxy_prediction"],22)
    def test_policy_revision(self):
        r=forecast("2024-01",data=self.d)
        self.assertEqual([x["slots"] for x in r["daily_schedule"][:15]],[20]*15)
        self.assertEqual([x["slots"] for x in r["daily_schedule"][15:]],[24]*16)
    def test_later_revision_not_visible_march(self):
        r=forecast("2024-03",data=self.d);self.assertEqual(r["proxy_prediction"],24)
        self.assertNotIn("ACP_A08_2024",[s["source_id"] for s in r["sources_used"]])
    def test_february_leap_year(self):
        x=forecast("2024-02",data=self.d);r=score(x,"2024-03-09",data=self.d);self.assertEqual(len(x["daily_schedule"]),29)
        self.assertEqual(r["actual"],662/29)
    def test_may_maintenance(self):
        x=forecast("2024-05",data=self.d);self.assertEqual([x["slots"] for x in x["daily_schedule"]],[27]*6+[24]*9+[31]*16)
    def test_future_observation_changes_do_not_leak(self):
        a=forecast("2023-12",data=self.d);d=deepcopy(self.d)
        for o in d[3]:
            if o["available_date_assumed"]>"2023-12-01":o["raw_count"]+=99999
        self.assertEqual(forecast("2023-12",data=d),a)
    def test_future_policy_changes_do_not_leak(self):
        a=forecast("2024-03",data=self.d);d=deepcopy(self.d)
        for p in d[2]:
            if p["available_date_assumed"]>"2024-03-01":p["booking_slots_daily"]+=1000
        self.assertEqual(forecast("2024-03",data=d),a)
    def test_before_and_after_publication_proxy(self):
        x=forecast("2023-12",data=self.d)
        self.assertIsNone(score(x,"2024-01-10",data=self.d)["actual"])
        self.assertEqual(score(x,"2024-01-11",data=self.d)["actual_count"],748)
    def test_score_wrong_scope(self):
        x=forecast("2023-12",data=self.d);d=deepcopy(self.d);d[3][2]["scope_id"]="GEO:ISO:JP"
        self.assertIsNone(score(x,"2024-01-11",data=d)["actual"])
    def test_score_wrong_unit(self):
        x=forecast("2023-12",data=self.d);d=deepcopy(self.d);d[3][2]["unit"]="t/day"
        self.assertIsNone(score(x,"2024-01-11",data=d)["actual"])
    def test_missing_policy_is_not_zero(self):
        d=deepcopy(self.d);d[2].clear()
        x=forecast("2023-12",data=d);self.assertEqual(x["status"],"BLOCKED");self.assertIsNone(x["proxy_prediction"])
    def test_missing_baseline_blocks(self):
        d=deepcopy(self.d);d[3].clear()
        self.assertEqual(forecast("2023-12",data=d)["reason"],"NO_AVAILABLE_BASELINE")
    def test_conflicting_policy(self):
        d=deepcopy(self.d);p=deepcopy(d[2][0]);p["record_id"]="OTHER";p["booking_slots_daily"]=21;d[2].append(p)
        self.assertEqual(forecast("2023-12",data=d)["reason"],"CONFLICTING_SAME_DAY_POLICY")
    def test_ambiguous_outcome_blocks(self):
        x=forecast("2023-12",data=self.d);d=deepcopy(self.d);o=deepcopy(d[3][2]);o["observation_id"]="OTHER";d[3].append(o)
        self.assertEqual(score(x,"2024-01-11",data=d)["status"],"AMBIGUOUS_OUTCOME")
    def test_tamper(self):
        x=forecast("2023-12",data=self.d);verify_report(x);x["proxy_prediction"]=100
        with self.assertRaises(ValueError):score(x,"2024-01-11",data=self.d)
    def test_late_forecast_cutoff(self):
        with self.assertRaises(ValueError):forecast("2023-12","2023-12-02",data=self.d)
    def test_no_downstream_inference(self):
        r=forecast("2023-12",data=self.d);self.assertTrue(all(v=="BLOCKED_UNBOUND" or v is None for v in r["downstream"].values()))
        self.assertFalse(r["graph_write"]);self.assertFalse(r["actual_target_used"])
    def test_scoring_does_not_change_frozen_run(self):
        x=forecast("2023-12",data=self.d);a=deepcopy(x);score(x,"2024-01-11",data=self.d);self.assertEqual(x,a)
if __name__=="__main__":unittest.main(verbosity=2)
