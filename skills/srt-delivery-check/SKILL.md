---
name: srt-delivery-check
description: "Check an SRT before delivery for malformed cues, timing overlaps, line limits and subtitles past the end of a clip. Use for read-only subtitle QC or 字幕交付检查, including reports for a specific duration or house style."
---

# SRT delivery check

Run the bundled checker locally with Python 3.11 or later. Resolve the script relative to this file and pass the actual SRT path. Leave the original untouched.

```sh
python scripts/check_srt.py "captions.srt" --json
```

- Use `--media-ms` only when the clip length is known and its time origin matches the subtitles. For an 11-second clip use `--media-ms 11000`. The checker does not read video.
- Match the requested delivery rules with `--max-lines`, `--max-chars`, `--min-ms` and `--max-ms`. Defaults are 2 lines per cue, 42 characters per line and 500–7000 ms inclusive. State these as review thresholds. Character counts use Unicode code points after stripping surrounding whitespace and common styling. They cannot predict rendered width.
- Expect numbered SRT blocks separated by blank lines with `HH:MM:SS,mmm --> HH:MM:SS,mmm`. Inputs can be UTF-8 with or without BOM, UTF-16 with BOM, or GB18030 as fallback.

Exit 0 means no findings under the chosen checks. Exit 1 returns findings to review. Exit 2 means the check could not run. Never treat an input or argument error as a clean report.

Report the cue count and group findings by action. Start with malformed blocks and invalid timing, then overlaps and clip overruns, then line and duration limits. Use one-based file positions (`cue`, `line`), since printed SRT numbers may be wrong. For overlaps give both locations and `overlap_ms`. Two speakers may intentionally talk over each other. Suggest reviewing that interval before making a cut.

Use `issue_count` for the total. The checker lists at most 1,000 overlap pairs. If `omitted_overlaps` is present, disclose how many pairs were counted without details. Other findings still appear in full.

The report omits paths and dialogue. Share only the locations and measurements needed for the request. A clean result does not establish audio sync, translation quality or compatibility with a particular editor.
