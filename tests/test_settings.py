"""settings.py: every setting in one file, ~/.claude/mama/settings.yml, read by the scripts and the
hook; and resources.py's load-aware start/hold. Run: python3 tests/test_settings.py"""
import json
import os
import re
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import Base  # noqa: E402


class Settings(Base):
    def path(self):
        return os.path.join(self.home, ".claude", "mama", "settings.yml")

    def write(self, text):
        with open(self.path(), "w", encoding="utf-8") as f:
            f.write(text)

    def values(self, out):
        return dict(re.findall(r"(\w+)=(\S+)", out.splitlines()[0]))

    def test_the_file_is_created_with_every_default(self):
        out = self.run_s("settings.py")
        self.assertTrue(os.path.isfile(self.path()))
        v = self.values(out)
        self.assertEqual((v["supervisor"], v["planner"], v["coder"], v["operator"], v["effort"]),
                         ("opus", "fable", "sonnet", "opus", "medium"))
        self.assertEqual((v["build_agents"], v["auto_raise"], v["hunt_rounds_full"], v["quick_tokens"]),
                         ("8", "1.5x", "2", "300k"))
        self.assertNotIn("problem", out)

    def test_the_users_values_win_and_bad_ones_fall_back(self):
        self.write("coder: opus   # I want Opus everywhere\nbuild_agents: 3\neffort: huge\nquick_tokens: 500k\n"
                   "colour: blue\nauto_update: off\n")
        out = self.run_s("settings.py")
        v = self.values(out)
        self.assertEqual((v["coder"], v["build_agents"], v["effort"], v["quick_tokens"], v["auto_update"]),
                         ("opus", "3", "medium", "500k", "off"))
        self.assertIn("effort: 'huge' isn't valid, using medium", out)
        self.assertIn("unknown setting 'colour'", out)
        self.assertIn("settings (~/.claude/mama/settings.yml)", self.run_s("new-goal.py", self.store, "demo", "build", "x"))

    def test_resources_follow_the_caps_and_the_goals_own_running_steps(self):
        self.write("build_agents: 2\nread_agents: 3\nram_per_agent_gb: 0.25\ncores_per_agent: 0.25\ncoder: haiku\n")
        g = self.new_goal()
        v = self.values(self.run_s("resources.py", "6", self.store, "demo"))
        self.assertEqual((v["limit"], v["running"], v["start"], v["read_limit"]), ("2", "0", "2", "3"))
        self.assertIn("coder=haiku", self.run_s("resources.py", "6", self.store, "demo"))
        p = self.plan(g)
        for t in ("a", "b"):
            self.run_s("plan-set.py", p, "S+", f"title={t}", "verify=v")
        text = re.sub(r"^\| (S[12]) (.*)\| todo \|", r"| \1 \2| running |", self.read(p), flags=re.M)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        out = self.run_s("resources.py", "6", self.store, "demo")
        self.assertEqual(self.values(out)["start"], "0")  # both slots taken: hold, nothing new starts
        self.assertIn("hold: machine busy", out)
        t = time.time()
        out = self.run_s("resources.py", "6", self.store, "demo", "--wait", "0")
        self.assertLess(time.time() - t, 15)  # --wait 0 measures once more and returns
        self.assertEqual(self.values(out)["start"], "0")

    def test_resources_print_the_models_on_the_first_line(self):
        self.write("coder: sonnet\nplanner: opus\noperator: haiku\neffort: high\n")
        self.new_goal()
        out = self.run_s("resources.py", "6", self.store, "demo")
        first = out.splitlines()[0]
        self.assertRegex(first, r"^limit=\d+ running=0 start=\d+ read_limit=\d+ cores=")
        self.assertTrue(first.endswith(" planner=opus coder=sonnet operator=haiku effort=high"), first)
        self.assertNotIn("models:", out)

    def test_nothing_running_always_starts_one(self):
        self.write("cores_per_agent: 16\nram_per_agent_gb: 64\n")  # a machine far too small
        self.new_goal()
        v = self.values(self.run_s("resources.py", "4", self.store, "demo"))
        self.assertEqual(v["start"], "1")

    def test_the_hook_reads_the_supervisor_from_the_file(self):
        from test_mama import Hook
        h = Hook("test_a_turn_off_the_supervisor_model_tells_the_user_once")
        h.setUp()
        try:
            with open(os.path.join(h.home, ".claude", "mama", "settings.yml"), "w") as f:
                f.write("supervisor: sonnet\n")
            h.quiet_goal()
            h.turn_on("claude-sonnet-5-5")
            self.assertEqual(h.hook("stop"), "")
            h.turn_on("claude-opus-5-5")
            self.assertIn("/model sonnet", json.loads(h.hook("stop"))["systemMessage"])
        finally:
            h.tearDown()

    def settings_json(self, data=None):
        p = os.path.join(self.home, ".claude", "settings.json")
        if data is not None:
            with open(p, "w", encoding="utf-8") as f:
                json.dump(data, f)
        with open(p, encoding="utf-8") as f:
            return json.load(f)

    def test_compact_at_sets_follows_and_removes_claude_codes_auto_compact(self):
        key = "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"
        self.settings_json({"theme": "dark", "hooks": {}})
        self.assertIn("auto-compact set to 40%", self.run_s("compact.py"))
        s = self.settings_json()
        self.assertEqual((s["env"][key], s["theme"]), ("40", "dark"))  # the rest is kept
        self.write("compact_at: 55\n")
        self.run_s("compact.py")
        self.assertEqual(self.settings_json()["env"][key], "55")
        self.write("compact_at: off\n")
        self.run_s("compact.py")
        self.assertNotIn("env", self.settings_json())
        self.assertEqual(self.run_s("compact.py"), "")  # nothing left to do

    def test_compact_at_never_touches_the_users_own_value_or_a_missing_file(self):
        key = "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"
        self.run_s("compact.py")
        self.assertFalse(os.path.exists(os.path.join(self.home, ".claude", "settings.json")))
        self.settings_json({"env": {key: "70", "OTHER": "1"}})
        self.run_s("compact.py")
        self.assertEqual(self.settings_json()["env"], {key: "70", "OTHER": "1"})
        self.run_s("compact.py", "--remove")
        self.assertEqual(self.settings_json()["env"][key], "70")  # not mama's to remove

    def test_the_hook_applies_compact_at(self):
        from test_mama import Hook
        h = Hook("test_a_turn_off_the_supervisor_model_tells_the_user_once")
        h.setUp()
        try:
            p = os.path.join(h.home, ".claude", "settings.json")
            with open(p, "w") as f:
                json.dump({}, f)
            h.quiet_goal()
            h.hook("stop")
            with open(p) as f:
                self.assertEqual(json.load(f)["env"]["CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"], "40")
        finally:
            h.tearDown()


if __name__ == "__main__":
    unittest.main()
