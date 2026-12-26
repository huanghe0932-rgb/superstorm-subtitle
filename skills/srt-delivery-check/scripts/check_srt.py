"""Check one SRT file without changing it or printing dialogue or filenames."""

import argparse
import codecs
from heapq import heappop, heappush
from html import unescape
from itertools import islice
import json
from pathlib import Path
import re
import sys


STAMP = r"([0-9]{2}):([0-5][0-9]):([0-5][0-9]),([0-9]{3})"
RANGE = re.compile(STAMP + r"\s*-->\s*" + STAMP)
INDEX = re.compile(r"[0-9]+")
CLOCK = r"[0-9]{1,6}:[0-9]{1,2}(?::[0-9]{1,2})?(?:[.,:][0-9]+)?"
# An index gives us extra evidence for a broken timestamp. In dialogue,
# keep ordinary clock ranges such as "09:00:00 → 17:00:00" intact.
TIME_HINT = re.compile(CLOCK + r"\s*(?:[-=]+>|→|--)\s*" + CLOCK)
CUE_HINT = re.compile(CLOCK + r"\s*-->\s*" + CLOCK)
STYLE = re.compile(r"</?(?:b|i|s|u|font|span)(?:[ \t][^<>]*)?>|\{\\[^}]*\}", re.I)
OVERLAP_LIMIT = 1000


def decode(data):
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        text = data.decode("utf-16")
    elif data.startswith(codecs.BOM_UTF8):
        text = data.decode("utf-8-sig")
    else:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("gb18030")
    if "\0" in text:
        raise ValueError("Invalid text encoding.")
    return text


def milliseconds(h, m, s, ms):
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms)


def visible(line):
    text = unescape(STYLE.sub("", line))
    return text.replace("\u200b", "").replace("\ufeff", "").strip()


def looks_timed(line):
    return TIME_HINT.fullmatch(line) is not None


def check(text, *, media_ms=None, max_lines=2, max_chars=42, min_ms=500, max_ms=7000):
    """Use file-order ordinals as stable locations even when SRT indices are bad."""
    lines = [line.strip() for line in text.splitlines()]
    issues = []
    intervals = []
    previous = None
    cue = pos = 0

    def report(code, line, **details):
        issues.append(dict(code=code, cue=cue, line=line, **details))

    while pos < len(lines):
        if not lines[pos]:
            pos += 1
            continue
        cue += 1
        if pos and lines[pos - 1]:
            report("missing_separator", pos + 1)
        if INDEX.fullmatch(lines[pos]):
            if lines[pos].lstrip("0") != str(cue):
                report("bad_index", pos + 1)
            pos += 1
        elif not looks_timed(lines[pos]) and pos + 1 < len(lines) and looks_timed(lines[pos + 1]):
            report("bad_index", pos + 1)
            pos += 1
        else:
            report("missing_index", pos + 1)

        row = min(pos + 1, len(lines))
        match = RANGE.fullmatch(lines[pos]) if pos < len(lines) else None
        if match is None:
            report("bad_timecode", row)
        else:
            start = milliseconds(*match.groups()[:4])
            end = milliseconds(*match.groups()[4:])
            duration = end - start
            if previous is not None and start < previous:
                report("out_of_order", row)
            previous = start
            if duration <= 0:
                report("invalid_duration", row, duration_ms=duration)
            else:
                intervals.append((start, cue, row, end))
                if duration < min_ms:
                    report("too_short", row, duration_ms=duration, limit_ms=min_ms)
                if duration > max_ms:
                    report("too_long", row, duration_ms=duration, limit_ms=max_ms)
            if media_ms is not None and end > media_ms:
                report("past_media_end", row, excess_ms=end - media_ms)
        if pos < len(lines) and lines[pos]:
            pos += 1

        first = pos
        has_text = False
        while pos < len(lines) and lines[pos]:
            # Recover adjacent cues without treating a standalone number as an index.
            line = lines[pos]
            if CUE_HINT.fullmatch(line) or (INDEX.fullmatch(line) and pos + 1 < len(lines)
                                            and looks_timed(lines[pos + 1])):
                break
            length = len(visible(line))
            has_text |= length > 0
            if length > max_chars:
                report("line_too_long", pos + 1, chars=length, limit_chars=max_chars)
            pos += 1
        if not has_text:
            report("empty_text", row)
        if pos - first > max_lines:
            report("too_many_lines", first + max_lines + 1, lines=pos - first, limit_lines=max_lines)

    cue_count = cue
    if not cue_count:
        report("empty_file", 1)

    # The heap size counts every overlap even after the detail budget is spent.
    active = []
    overlaps = 0
    for start, cue, row, end in sorted(intervals):
        while active and active[0][0] <= start:
            heappop(active)
        for other_end, other_cue, other_line in islice(active, max(0, OVERLAP_LIMIT - overlaps)):
            report("overlap", row, other_cue=other_cue, other_line=other_line,
                   overlap_ms=min(end, other_end) - start)
        overlaps += len(active)
        heappush(active, (end, cue, row))
    omitted = max(0, overlaps - OVERLAP_LIMIT)
    result = {"cue_count": cue_count, "issue_count": len(issues) + omitted, "issues": issues}
    if omitted:
        result["omitted_overlaps"] = omitted
    return result


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse can echo filenames and arbitrary argument values on failure.
        raise ValueError("Invalid arguments. See --help.")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(prog="check_srt.py", description=__doc__, allow_abbrev=False)
    parser.add_argument("file", type=Path, metavar="FILE")
    parser.add_argument("--media-ms", type=int, metavar="N", help="Optional media duration")
    parser.add_argument("--max-lines", type=int, default=2, metavar="N", help="Lines per cue (2)")
    parser.add_argument("--max-chars", type=int, default=42, metavar="N", help="Characters per line (42)")
    parser.add_argument("--min-ms", type=int, default=500, metavar="N", help="Minimum cue duration (500)")
    parser.add_argument("--max-ms", type=int, default=7000, metavar="N", help="Maximum cue duration (7000)")
    parser.add_argument("--json", action="store_true", help="Emit a JSON report")
    try:
        args = parser.parse_args(argv)
        if (min(args.max_lines, args.max_chars, args.max_ms) <= 0 or
                not 0 <= args.min_ms <= args.max_ms or
                (args.media_ms is not None and args.media_ms <= 0)):
            raise ValueError("Use positive limits and 0 <= min-ms <= max-ms.")
        try:
            text = decode(args.file.read_bytes())
        except (OSError, ValueError):
            raise ValueError("Cannot read or decode input.") from None
    except ValueError as exc:
        message = str(exc)
        if "--json" in argv:
            print(json.dumps({"error": message}))
        else:
            print(message, file=sys.stderr)
        return 2

    result = check(text, media_ms=args.media_ms, max_lines=args.max_lines,
                   max_chars=args.max_chars, min_ms=args.min_ms, max_ms=args.max_ms)
    if args.json:
        print(json.dumps(result))
    else:
        cues, issues = result["cue_count"], result["issue_count"]
        print(f"{cues} cue{'s' if cues != 1 else ''}, {issues} issue{'s' if issues != 1 else ''}")
        for issue in result["issues"]:
            details = " ".join(f"{k}={v}" for k, v in issue.items() if k != "code")
            print(f"{issue['code']} {details}")
        if "omitted_overlaps" in result:
            print(f"Additional overlap pairs counted but not shown: {result['omitted_overlaps']}")
    return int(bool(result["issues"]))


if __name__ == "__main__":
    sys.exit(main())
