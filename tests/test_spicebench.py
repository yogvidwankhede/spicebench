import shutil
import unittest

from spicebench.check import check
from spicebench.netlist import NetlistError, parse, value
from spicebench.tasks import generate

HAS_SPICE = shutil.which("ngspice") is not None


class Netlist(unittest.TestCase):
    def test_suffixes_follow_spice_rules(self):
        self.assertEqual(value("10k"), 10_000)
        self.assertAlmostEqual(value("1M"), 1e-3)
        self.assertAlmostEqual(value("2meg"), 2e6)
        self.assertAlmostEqual(value("100nF"), 1e-7)

    def test_commands_never_reach_the_simulator(self):
        for bad in ("```\n.control\nshell rm -rf /\n.endc\n```", "```\nR1 in out 1k; x\nshell ls\n```",
                    "```\nB1 out 0 V=1\n```", "```\nE1 out 0 in 0 10\n```"):
            with self.assertRaises(NetlistError):
                parse(bad)

    def test_prose_without_code_block(self):
        self.assertEqual(len(parse("Use:\nR1 in out 1k\nR2 out 0 1k\nDone.")), 2)


@unittest.skipUnless(HAS_SPICE, "ngspice not installed")
class Simulation(unittest.TestCase):
    def test_every_reference_solution_passes(self):
        for task in generate():
            passed, message = check(task, task.reference)
            self.assertTrue(passed, f"{task.id}: {message}")

    def test_wrong_circuit_fails_for_every_task(self):
        for task in generate(per_family=3):
            passed, _ = check(task, "R1 in out 1k\nR2 out 0 1meg")
            self.assertFalse(passed, task.id)

    def test_floating_output_is_reported(self):
        passed, message = check(generate(1)[0], "R1 in a 1k\nC1 b out 1n")
        self.assertFalse(passed)
        self.assertTrue(message)


if __name__ == "__main__":
    unittest.main()
