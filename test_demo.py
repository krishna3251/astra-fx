"""Optional choices for both agents. No rendering or user inputs required."""
from argparse import Namespace
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

import demo


def options(*values, ask=False):
    return demo.configure(Namespace(list=False, ask=ask, values=values))


class DemoOptions(unittest.TestCase):
    def test_defaults_match_originals(self):
        shot, stack = options()
        self.assertEqual(shot, json.loads((demo.ROOT / "motion.json").read_text()))
        self.assertEqual(stack, json.loads((demo.ROOT / "layers.json").read_text()))

    def test_partial_changes(self):
        shot, stack = options("zoom=1.15", "glow=0.4", "speed=skip", "title_opacity=0.65")
        expected, layers = options()
        for name, value in (("zoom", 1.15), ("glow", 0.4)):
            for key in expected["tracks"][name]:
                key["v"] = value
        layers["layers"][3]["opacity"] = 0.65
        self.assertEqual((shot, stack), (expected, layers))

    def test_valid_limits_and_zero(self):
        shot, stack = options("speed=0", "object_shutter=360", "samples=16", "shutter=180",
                              "gain=4", "foreground_opacity=0")
        self.assertEqual(shot["tracks"]["speed"][0]["v"], 0)
        self.assertEqual(shot["object_shutter"], 360)
        self.assertEqual(stack["layers"][2]["gain"], 4)
        self.assertEqual(stack["layers"][4]["opacity"], 0)

    def test_reject_before_output(self):
        for line in ("speed=8.1", "zoom=0", "glow=nan", "samples=2.5", "zoom=2 zoom=3",
                     "gain=inf", "title_opacity=-1", "unknown=1", "zoom", "roll=",
                     "interpolation=nearest object_shutter=10"):
            with self.subTest(line=line), redirect_stderr(StringIO()), patch("demo.tempfile.mkdtemp") as create:
                with self.assertRaises(SystemExit) as err:
                    demo.main(["--set", *line.split()])
                self.assertEqual(err.exception.code, 2)
                create.assert_not_called()

    def test_terminal_answers(self):
        with patch("sys.stdin.isatty", return_value=True), redirect_stdout(StringIO()):
            for reply in ("", "skip", "Use defaults", "defaults", EOFError()):
                with patch("builtins.input", side_effect=[reply]) as ask:
                    self.assertEqual(options(ask=True), options())
                    ask.assert_called_once()
            with patch("builtins.input", return_value="zoom=1.2, glow=skip, shake=0.01"):
                self.assertEqual(options(ask=True), options("zoom=1.2", "shake=0.01"))

    def test_no_prompt_in_automation(self):
        with patch("sys.stdin.isatty", return_value=False), redirect_stdout(StringIO()), patch("builtins.input") as ask:
            self.assertEqual(options(ask=True), options())
            ask.assert_not_called()

    def test_list_is_read_only(self):
        with redirect_stdout(StringIO()) as out, patch("demo.tempfile.mkdtemp") as create:
            demo.main(["--list"])
            create.assert_not_called()
            self.assertIn("speed=1 ", out.getvalue())
            self.assertIn("title_opacity=1 ", out.getvalue())
