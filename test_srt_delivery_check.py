import contextlib
from io import StringIO
import json
from pathlib import Path
import runpy
import subprocess
import sys
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "skills" / "srt-delivery-check" / "scripts" / "check_srt.py"
SAMPLE = ROOT / "examples" / "harbor.dual.srt"
MAIN = runpy.run_path(str(SCRIPT))["main"]
SINGLE = "1\n00:00:00,000 --> 00:00:00,500\n私密台词"


def invoke(content, *options, encoding="utf-8", status=1):
    """Run the CLI with in-memory fixtures, leaving the working directory untouched."""
    data = content.encode(encoding) if isinstance(content, str) else content
    stdout, stderr = StringIO(), StringIO()
    with patch.object(Path, "read_bytes", return_value=data), \
            contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = MAIN(["private-client.srt", "--json", *options])
    output = json.loads(stdout.getvalue())
    if code != status or stderr.getvalue():
        raise AssertionError((code, output, stderr.getvalue()))
    return output


class DeliveryTests(unittest.TestCase):
    def test_real_cli_example_and_read_only(self):
        before = SAMPLE.read_bytes(), SAMPLE.stat().st_mtime_ns
        cmd = [sys.executable, "-B", SCRIPT, SAMPLE]
        result = subprocess.run(cmd, capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, b"")
        self.assertIn(b"line_too_long cue=1 line=4", result.stdout)
        self.assertNotIn(b"harbor.dual", result.stdout)
        self.assertNotIn(b"clock tower", result.stdout)
        clean = subprocess.run(cmd + ["--max-chars", "60", "--json"], capture_output=True)
        self.assertEqual(clean.returncode, 0)
        self.assertEqual(json.loads(clean.stdout), {"cue_count": 3, "issue_count": 0, "issues": []})
        self.assertEqual(before, (SAMPLE.read_bytes(), SAMPLE.stat().st_mtime_ns))

    def test_encodings_and_exact_limits(self):
        text = SINGLE + "\n2026\n\n2\n00:00:00,500 --> 00:00:07,500\n<i>中</i>文&amp;字"
        for encoding in ("utf-8", "utf-8-sig", "utf-16", "gb18030"):
            with self.subTest(encoding=encoding):
                data = invoke(text.replace("\n", "\r\n"), "--media-ms", "7500", "--max-chars",
                              "4", encoding=encoding, status=0)
                self.assertEqual(data["cue_count"], 2)
                self.assertEqual(data["issues"], [])
        self.assertEqual(invoke(b"\xfe\xff" + SINGLE.encode("utf-16-be"), status=0)["cue_count"], 1)

    def test_nonadjacent_and_out_of_order_overlaps(self):
        text = ("1\n00:00:01,000 --> 00:00:06,000\nA\n\n"
                "2\n00:00:04,000 --> 00:00:06,500\nB\n\n"
                "3\n00:00:02,000 --> 00:00:04,000\nC")
        data = invoke(text)
        self.assertEqual((data["cue_count"], data["issue_count"]), (3, 3))
        self.assertIn({"code": "out_of_order", "cue": 3, "line": 10}, data["issues"])
        pairs = {(i["cue"], i["line"], i["other_cue"], i["other_line"], i["overlap_ms"])
                 for i in data["issues"] if i["code"] == "overlap"}
        self.assertEqual(pairs, {(2, 6, 1, 2, 2000), (3, 10, 1, 2, 2000)})

    def test_three_simultaneous_cues(self):
        text = "\n\n".join(str(n) + SINGLE[1:] for n in range(1, 4))
        overlaps = invoke(text)["issues"]
        self.assertEqual([(i["cue"], i["other_cue"], i["overlap_ms"]) for i in overlaps],
                         [(2, 1, 500), (3, 1, 500), (3, 2, 500)])

    def test_overlap_limit_counts_every_pair_and_keeps_other_checks(self):
        count = 2000
        text = "\n\n".join(str(n) + SINGLE[1:] for n in range(1, count + 1))
        text += f"\n\n{count + 1}\n00:00:01,000 --> 00:00:01,020\nok"
        result = invoke(text)
        pairs = count * (count - 1) // 2
        self.assertEqual(result["issue_count"], pairs + 1)
        self.assertEqual(result["omitted_overlaps"], pairs - 1000)
        self.assertEqual(len(result["issues"]), 1001)
        self.assertIn("too_short", [i["code"] for i in result["issues"]])
        with patch.object(Path, "read_bytes", return_value=text.encode()), \
                contextlib.redirect_stdout(StringIO()) as output:
            self.assertEqual(MAIN(["test.srt"]), 1)
            self.assertIn(f"counted but not shown: {pairs - 1000}", output.getvalue())

    def test_plain_summary_singular(self):
        with patch.object(Path, "read_bytes", return_value=SINGLE.encode()), \
                contextlib.redirect_stdout(StringIO()) as output:
            self.assertEqual(MAIN(["test.srt", "--min-ms", "501"]), 1)
            self.assertEqual(output.getvalue().splitlines()[0], "1 cue, 1 issue")

    def test_broken_block_and_missing_separators(self):
        text = (SINGLE + "\n2\n00:00:66,000 --> 00:00:07,000\nBad\n"
                "3\n00:00:07,000 --> 00:00:07,000\n\n"
                "4\n00:00:09,000 --> 00:00:08,999\nTail")
        data = invoke(text)
        self.assertEqual(data["cue_count"], 4)
        self.assertEqual([(i["code"], i["cue"], i["line"]) for i in data["issues"]], [
            ("missing_separator", 2, 4), ("bad_timecode", 2, 5), ("missing_separator", 3, 7),
            ("invalid_duration", 3, 8), ("empty_text", 3, 8), ("invalid_duration", 4, 11)])

    def test_clock_phrases_and_arrows_in_dialogue(self):
        for phrase in ("12:30-13:30 午休", "时间 --> 12:00", "10:00- 抵达", "Exit --> right"):
            with self.subTest(phrase=phrase):
                report = invoke(SINGLE.replace("私密台词", phrase), status=0)
                self.assertEqual(report["cue_count"], 1)

    def test_business_hours_before_a_malformed_run_on_cue(self):
        text = SINGLE.replace("私密台词", "09:00:00 → 17:00:00")
        self.assertEqual(invoke(text, status=0)["cue_count"], 1)
        result = invoke(text + "\n2\n00:03,800 --> 00:10,800\nClosed")
        self.assertEqual(result["cue_count"], 2)
        self.assertEqual([(i["code"], i["line"]) for i in result["issues"]],
                         [("missing_separator", 4), ("bad_timecode", 5)])

    def test_bad_indices_unreadable_blocks_and_empty_text(self):
        self.assertEqual(invoke("  \n\n")["issues"][0]["code"], "empty_file")
        text = ("garbage\n\nn\n00:00:00,500 --> 00:00:01,500\n<i></i>\n\n"
                "00:00:01,500 --> 00:00:02,000\nhello\n\n12\n")
        report = invoke(text)
        self.assertEqual(report["cue_count"], 4)
        self.assertEqual([i["code"] for i in report["issues"]],
                         ["missing_index", "bad_timecode", "empty_text", "bad_index", "empty_text",
                          "missing_index", "bad_index", "bad_timecode", "empty_text"])

    def test_overruns_limits_and_privacy(self):
        text = SINGLE + "\n{\\an8}<b>中文</b>\n42\n\n2\n00:00:00,500 --> 00:00:08,000\nfoo"
        data = invoke(text, "--min-ms", "600", "--media-ms", "7843", "--max-chars", "3")
        self.assertEqual([i["code"] for i in data["issues"]],
                         ["too_short", "line_too_long", "too_many_lines", "too_long", "past_media_end"])
        self.assertEqual(data["issues"][-1]["excess_ms"], 157)
        self.assertEqual(data["issues"][2]["line"], 5)
        self.assertNotIn("私密台词", str(data))
        self.assertNotIn("private-client", str(data))
        invoke(text, "--max-lines", "3", "--max-ms", "7500", status=0)

    def test_invalid_input_and_arguments_do_not_expose_values(self):
        for value in (b"\xff", b"\0\0", b"\xef\xbb\xbf\xae"):
            self.assertIn("error", invoke(value, status=2))
        for opts in (["--min-ms", "7001"], ["--max-lines", "0"], ["--media-ms", "-1"],
                     ["--max-ms", "secret-name"], ["--secret-name"]):
            err = invoke(SINGLE, *opts, status=2)
            self.assertIn("error", err)
            self.assertNotIn("secret-name", str(err))
        absent = subprocess.run([sys.executable, "-B", SCRIPT, ROOT / "private-client-missing.srt"],
                                capture_output=True)
        self.assertEqual(absent.returncode, 2)
        self.assertNotIn(b"private-client", absent.stderr + absent.stdout)


if __name__ == "__main__":
    unittest.main()
