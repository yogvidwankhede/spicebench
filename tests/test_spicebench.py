import hashlib
import json
import os
import random
import shutil
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from spicebench import run
from spicebench.check import check
from spicebench.export import SPLITS, dumps
from spicebench.figure import FIGURES, svg
from spicebench.montecarlo import circuit_yield, perturb
from spicebench.netlist import NetlistError, parse, render, value
from spicebench.power import _critical, power
from spicebench.report import category, lenient, mcnemar, paired_difference, wilson
from spicebench.prompts import PROMPTS
from spicebench.run import load_config, solve
from spicebench.tasks import confirm_set, dev_set, generate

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

    def test_internal_nodes_are_renamed(self):
        lines = render(parse("```\nR1 in v- 1k\nR2 v- OUT 2k\nX1 0 v- out opamp\n```"))
        self.assertEqual(lines, ["R1 in n1 1000", "R2 n1 out 2000", "X1 0 n1 out opamp"])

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


class Dataset(unittest.TestCase):
    def test_dev_and_test_share_no_request(self):
        self.assertFalse({t.request for t in generate()} & {t.request for t in dev_set()})

    def test_confirm_requests_are_new_distinct_and_balanced(self):
        tasks = confirm_set()
        requests = [t.request for t in tasks]
        self.assertEqual(len(set(requests)), len(requests))
        self.assertFalse(set(requests) & {t.request for t in generate() + dev_set()})
        self.assertEqual(len({t.kind for t in tasks[:10]}), 10)
        self.assertEqual(confirm_set(per_family=5), tasks[:50])

    def test_original_sixty_tasks_are_frozen(self):
        text = "".join(t.id + t.request + t.reference for t in generate()[:60])
        self.assertEqual(hashlib.sha256(text.encode()).hexdigest()[:16], "fc12b5a0a5bfb1bc")

    def test_committed_files_match_the_generator(self):
        for split, make in SPLITS.items():
            self.assertEqual(Path(f"data/{split}.jsonl").read_text(), dumps(make()), split)


class Harness(unittest.TestCase):
    def test_prompt_contains_no_copyable_netlist(self):
        for name in ("reasoning-v3", "reasoning-v4", "reasoning-v5"):
            with self.assertRaises(NetlistError, msg=name):
                parse(PROMPTS[name])

    def test_retry_modes_share_the_first_attempt(self):
        seen = []

        def ask(messages):
            seen.append(messages[-1]["content"])
            return {"output": "no idea", "finish_reason": "stop"}

        histories = solve(ask, generate(1)[0], 3)
        self.assertEqual(len(seen), 5)
        self.assertIs(histories["feedback"][0], histories["blind_retry"][0])
        self.assertIn("no component lines", seen[1])
        self.assertNotIn("no component lines", seen[3])


class Configs(unittest.TestCase):
    def test_every_committed_config_loads(self):
        files = list(Path("configs").glob("*.json"))
        self.assertTrue(files)
        for path in files:
            config = load_config(path, {})
            self.assertIn(config["prompt"], PROMPTS, path)


class Statistics(unittest.TestCase):
    def test_committed_figures_match_the_results(self):
        for path, (title, specs) in FIGURES.items():
            groups = [(label, json.loads(Path(f).read_text())) for label, f in specs]
            self.assertEqual(Path(path).read_text(), svg(title, groups), path)

    def test_lenient_parsing_only_forgives_format(self):
        self.assertEqual(parse(lenient("R R1 in out 1.5 k\nX X1 0 n out opamp")),
                         parse("R1 in out 1.5k\nX1 0 n out opamp"))

    def test_figure_labels_match_the_results(self):
        rows = [{"history": [{"passed": False}, {"passed": True}]}, {"history": [{"passed": False}]}]
        picture = svg("t", [("a<b", {"feedback": rows, "blind_retry": rows})])
        ElementTree.fromstring(picture)
        self.assertIn("0% (0/2)", picture)
        self.assertEqual(picture.count("50% (1/2)"), 2)

    def test_intervals_and_paired_test(self):
        low, high = wilson(0, 60)
        self.assertEqual(low, 0)
        self.assertAlmostEqual(high, 0.060, places=3)
        self.assertEqual(mcnemar(0, 0), 1.0)
        self.assertAlmostEqual(mcnemar(6, 0), 0.03125)

    def test_power_matches_the_exact_test(self):
        for m in range(1, 60):
            brute = max((k for k in range(m // 2 + 1) if 2 * k < m and mcnemar(k, m - k) < 0.05), default=-1)
            self.assertEqual(_critical(m, 0.05), brute, m)
        self.assertLessEqual(power(200, 0.1, 0.1), 0.05)
        self.assertLess(power(100, 0.15, 0.05), power(200, 0.15, 0.05))
        self.assertGreater(power(200, 0.15, 0.05), 0.8)

    def test_paired_difference(self):
        diff, low, high = paired_difference(15, 5, 100)
        self.assertAlmostEqual(diff, 0.10)
        self.assertLess(low, diff)
        self.assertGreater(high, diff)

    def test_truncation_is_its_own_failure(self):
        self.assertEqual(category({"message": "no component lines found", "finish_reason": "length"}),
                         "ran out of tokens")

    def test_perturbed_values_stay_within_tolerance_and_repeat(self):
        parts = parse("R1 in out 1k\nC1 out 0 100n")
        a = perturb(parts, random.Random(1))
        self.assertEqual(a, perturb(parts, random.Random(1)))
        self.assertLessEqual(abs(value(a[0][3]) / 1e3 - 1), 0.01)
        self.assertLessEqual(abs(value(a[1][3]) / 1e-7 - 1), 0.05)


@unittest.skipUnless(HAS_SPICE, "ngspice not installed")
class Grading(unittest.TestCase):
    def task(self, kind, split=generate):
        return next(t for t in split() if t.kind == kind)

    def test_every_dev_reference_passes(self):
        for task in dev_set():
            passed, message = check(task, task.reference)
            self.assertTrue(passed, f"{task.id}: {message}")

    def test_every_confirm_reference_passes(self):
        for task in confirm_set():
            passed, message = check(task, task.reference)
            self.assertTrue(passed, f"{task.id}: {message}")

    def test_capacitor_is_not_a_resistive_divider(self):
        task = self.task("divider")
        self.assertFalse(check(task, task.reference + "\nC1 out 0 1u")[0])

    def test_first_order_filter_is_not_butterworth(self):
        task = self.task("butterworth")
        c = 1 / (2 * 3.141592653589793 * task.target["f"] * 10_000)
        passed, message = check(task, f"R1 in out 10k\nC1 out 0 {c:.6g}")
        self.assertFalse(passed, message)

    def test_passive_lcr_butterworth_is_accepted(self):
        task = self.task("butterworth")
        w, r = 2 * 3.141592653589793 * task.target["f"], 1000
        passed, message = check(task, f"L1 in out {2 ** 0.5 * r / w:.6g}\nC1 out 0 {1 / (2 ** 0.5 * r * w):.6g}\n"
                                      f"R1 out 0 {r}")
        self.assertTrue(passed, message)

    def test_loaded_divider_needs_the_load_accounted_for(self):
        task = self.task("loaded_divider")
        ratio = task.target["ratio"]
        passed, _ = check(task, f"R1 in out {10_000 * (1 - ratio):.6g}\nR2 out 0 {10_000 * ratio:.6g}")
        self.assertFalse(passed)

    def test_yield_ignores_design_rules_on_drawn_values(self):
        task = self.task("noninverting")
        self.assertEqual(circuit_yield(task, task.reference, samples=20), 1.0)



class Cache(unittest.TestCase):
    def test_replies_survive_a_restart(self):
        calls = []

        def ask(messages):
            calls.append(messages)
            return {"output": "x", "finish_reason": "stop", "completion_tokens": 1}

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "r.jsonl")
            config = {"model": "m", "max_tokens": 10}
            run.cached(ask, path, config)([{"role": "user", "content": "a"}])
            with open(path, "a") as f:
                f.write("\n{\"key\": ")  # killed mid-write
            again = run.cached(ask, path, config)
            self.assertEqual(again([{"role": "user", "content": "a"}])["output"], "x")
            self.assertEqual(len(calls), 1)
            run.cached(ask, path, {**config, "max_tokens": 20})([{"role": "user", "content": "a"}])
            self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
