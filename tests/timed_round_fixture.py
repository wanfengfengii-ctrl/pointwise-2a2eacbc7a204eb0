import json
import unittest

from tests.support import HttpCase, line, starts


def seed_room(client):
    release = client.make_release([
        line("A", 1, role="lead"),
        line("X", 1, role="lead", pause=2),
        line("E", 1, role="echo", pause=2),
        line("Z", 1, role="cue"),
    ], roles=["lead", "echo", "cue"])
    warmup = client.issue(1, "timed-warmup", role="lead")
    return release, warmup


class OrdinaryClockContrast(HttpCase):
    def test_warmup_pause_changes_later_role_starts(self):
        release, warmup = seed_room(self)
        self.assertEqual(starts(warmup), [0, 1])
        roles = ("echo", "cue")
        initial = [starts(self.schedule(role, version=release["version"]))[0] for role in roles]
        self.assertEqual(initial, [4, 7])
        observed = []
        for round_no, pause in ((2, 1), (3, 2)):
            receipt = self.feedback(warmup, f"coach-{round_no}", pause=pause)
            self.assertEqual(receipt["source"]["release_position"], 1)
            observed.append([starts(self.issue(round_no, f"{role}-{round_no}", role=role))[0]
                             for role in roles])
        self.assertEqual(observed, [[5, 8], [6, 9]])
        self.assertEqual(self.read_sheet(warmup), warmup)
        print(json.dumps({"version": release["version"], "warmup_sheet_no": warmup["sheet_no"],
                          "ordinary_echo_cue": observed}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
