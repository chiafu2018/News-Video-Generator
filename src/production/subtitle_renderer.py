"""16:9 Subtitle Renderer - Generates both SRT (clean YouTube upload) and styled ASS (FFmpeg libass)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import List


CJK_PATTERN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
WORD_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9]+(?:['-][A-Za-z0-9]+)*|.")
SPOKEN_TOKEN_PATTERN = re.compile(
    r"[\u3400-\u9fff\uf900-\ufaff]|[A-Za-z]+(?:[-'][A-Za-z]+)*|\d+(?:\.\d+)?%?"
)
HIGHLIGHT_MARKUP_PATTERN = re.compile(r"\*\*(.+?)\*\*|!!(.+?)!!")

SUBTITLE_RENDERER_VERSION = 8

# ASS BGR hex color codes (&HBBGGRR&) matching our warm editorial palette
ASS_PLAIN_COLOR = "&H00FFFFFF&"      # White
ASS_HIGHLIGHT_COLOR = "&H004FD5FF&"  # Warm luminous gold (#FFD54F)
ASS_WARNING_COLOR = "&H006B6BFF&"    # Vibrant coral-red (#FF6B6B)
ASS_OUTLINE_COLOR = "&H001C1C1C&"    # Deep charcoal outline
ASS_SHADOW_COLOR = "&H90000000&"     # Subtle soft shadow


def parse_subtitle_runs(line: str) -> list[tuple[str, str]]:
    """
    Parse inline subtitle emphasis markup:
    - `**keyword**` -> ("keyword", "highlight")
    - `!!warning!!` -> ("warning", "warning")
    - plain text    -> (text, "plain")
    """
    runs: list[tuple[str, str]] = []
    cursor = 0
    for match in HIGHLIGHT_MARKUP_PATTERN.finditer(line):
        if match.start() > cursor:
            runs.append((line[cursor : match.start()], "plain"))
        if match.group(1) is not None:
            runs.append((match.group(1), "highlight"))
        elif match.group(2) is not None:
            runs.append((match.group(2), "warning"))
        cursor = match.end()
    if cursor < len(line):
        runs.append((line[cursor:], "plain"))
    return [(text, style) for text, style in runs if text]


def strip_subtitle_markup(text: str) -> str:
    """Strip ** and !! markup for clean YouTube SRT export."""
    return HIGHLIGHT_MARKUP_PATTERN.sub(lambda m: m.group(1) or m.group(2) or "", text)


def _escape_ass_text(text: str) -> str:
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")


def format_ass_styled_lines(lines: List[str]) -> str:
    """Convert lines with **gold** and !!red!! markup into ASS override tags."""
    rendered_lines: List[str] = []
    for line in lines:
        parts: List[str] = []
        for run_text, style in parse_subtitle_runs(line):
            escaped = _escape_ass_text(run_text)
            if style == "highlight":
                parts.append(f"{{\\c{ASS_HIGHLIGHT_COLOR}}}{escaped}{{\\c{ASS_PLAIN_COLOR}}}")
            elif style == "warning":
                parts.append(f"{{\\c{ASS_WARNING_COLOR}}}{escaped}{{\\c{ASS_PLAIN_COLOR}}}")
            else:
                parts.append(escaped)
        rendered_lines.append("".join(parts))
    return r"\N".join(rendered_lines)


class SubtitleRenderer:
    """Generate timed SRT + styled 16:9 ASS subtitle files from script segments."""

    def __init__(
        self,
        resolution: tuple[int, int] = (1920, 1080),
        font_name: str = "Microsoft JhengHei",
    ):
        self.width, self.height = int(resolution[0]), int(resolution[1])
        self.font_name = font_name

    def _clean_text(self, text: str) -> str:
        return (
            text.replace("\u2018", "'")
            .replace("\u2019", "'")
            .replace("\u201c", '"')
            .replace("\u201d", '"')
            .replace("\u2013", "-")
            .replace("\u2014", "--")
            .replace("\u2026", "...")
        )

    def _contains_cjk(self, text: str) -> bool:
        return bool(CJK_PATTERN.search(text))

    def _normalize_subtitle_text(self, text: str) -> str:
        return self._clean_text(text).replace("？", "?").replace("！", "!")

    def _count_spoken_units(self, text: str) -> float:
        plain_text = strip_subtitle_markup(text)
        weight = 0.0
        for token in SPOKEN_TOKEN_PATTERN.findall(plain_text):
            if len(token) == 1 and CJK_PATTERN.match(token):
                weight += 1.0
            elif token[0].isdigit():
                weight += max(1.0, len(token) * 0.65)
            else:
                weight += max(1.2, len(token) * 0.45)
        return weight

    def _split_sentence_units(self, text: str) -> List[str]:
        units: List[str] = []
        current = ""
        for char in self._normalize_subtitle_text(text):
            if char in "，、":
                if len(current.strip()) >= 14:
                    units.append(current.strip())
                    current = ""
                else:
                    current += " "
                continue
            if char == "。":
                if current.strip():
                    units.append(current.strip())
                current = ""
                continue
            current += char
            if char in "?!":
                if current.strip():
                    units.append(current.strip())
                current = ""
        if current.strip():
            units.append(current.strip())
        return units

    def _split_into_lines(self, text: str, max_chars: int = 20) -> List[str]:
        cleaned = " ".join(text.split())
        if len(cleaned) <= max_chars:
            return [cleaned] if cleaned else []

        if self._contains_cjk(cleaned):
            try:
                import jieba

                tokens = [t for t in jieba.cut(cleaned, cut_all=False) if t.strip()]
            except ImportError:
                tokens = WORD_TOKEN_PATTERN.findall(cleaned)
            return self._pack_tokens(tokens, max_chars=max_chars, separator="")

        return self._pack_tokens(cleaned.split(), max_chars=max_chars, separator=" ")

    def _pack_tokens(self, tokens: List[str], max_chars: int, separator: str = "") -> List[str]:
        lines: List[str] = []
        current_line = ""
        for token in tokens:
            candidate = f"{current_line}{separator}{token}".strip() if current_line else token
            if len(candidate) <= max_chars:
                current_line = candidate
                continue
            if current_line:
                lines.append(current_line)
            if len(token) > max_chars:
                lines.extend(token[i : i + max_chars] for i in range(0, len(token), max_chars))
                current_line = ""
            else:
                current_line = token
        if current_line:
            lines.append(current_line)
        return lines

    def _normalize_ai_cues(self, raw_cues: List) -> List[List[str]]:
        cues: List[List[str]] = []
        for cue in raw_cues:
            if isinstance(cue, str):
                raw_lines = cue.splitlines()
            elif isinstance(cue, list):
                raw_lines = [str(line) for line in cue]
            else:
                continue
            lines = [self._clean_text(line).strip() for line in raw_lines if str(line).strip()]
            if lines:
                cues.append(lines)
        return cues

    def _allocate_cue_times(
        self,
        start_time: float,
        end_time: float,
        cues: List[List[str]],
    ) -> List[tuple[float, float]]:
        if not cues:
            return []
        duration = max(0.0, end_time - start_time)
        weights = [self._count_spoken_units(" ".join(lines)) for lines in cues]
        total_weight = sum(weights)
        if total_weight <= 0:
            weights = [1.0 for _ in cues]
            total_weight = float(len(cues))

        times: List[tuple[float, float]] = []
        current_start = start_time
        for index, weight in enumerate(weights):
            current_end = (
                end_time
                if index == len(weights) - 1
                else current_start + (duration * weight / total_weight)
            )
            times.append((current_start, current_end))
            current_start = current_end
        return times

    def build_timed_cues(self, segments: List[dict]) -> List[dict]:
        """Convert timed narration segments into normalized timed cue entries."""
        entries: List[dict] = []
        for segment in segments:
            start_time = float(segment["start_time"])
            end_time = float(segment["end_time"])
            if end_time <= start_time:
                continue
            if segment.get("skip_subtitles"):
                continue

            raw_ai_cues = segment.get("subtitles")
            ai_cues = self._normalize_ai_cues(raw_ai_cues) if isinstance(raw_ai_cues, list) else []
            if ai_cues:
                cues = ai_cues
            else:
                text = str(segment.get("text", "")).strip()
                if not text:
                    continue
                units = self._split_sentence_units(text)
                if not units:
                    units = [self._normalize_subtitle_text(text)]
                cues = []
                for unit in units:
                    max_chars = 18 if self._contains_cjk(unit) else 38
                    lines = self._split_into_lines(unit, max_chars=max_chars)
                    # Keep at most 2 lines per cue for clean 16:9 reading rhythm.
                    for i in range(0, len(lines), 2):
                        cues.append(lines[i : i + 2])

            cue_times = self._allocate_cue_times(start_time, end_time, cues)
            for cue_lines, (cue_start, cue_end) in zip(cues, cue_times):
                entries.append(
                    {
                        "start": cue_start,
                        "end": cue_end,
                        "lines": cue_lines,
                    }
                )
        return entries

    def generate_files(
        self,
        segments: List[dict],
        srt_path: str | Path,
        ass_path: str | Path,
    ) -> tuple[str, str]:
        """Write both clean SRT (for YouTube CC) and styled ASS (for FFmpeg libass burn-in)."""
        entries = self.build_timed_cues(segments)

        srt_file = Path(srt_path)
        ass_file = Path(ass_path)
        srt_file.parent.mkdir(parents=True, exist_ok=True)
        ass_file.parent.mkdir(parents=True, exist_ok=True)

        # 1. Clean SRT (markup stripped so YouTube CC renders cleanly)
        srt_blocks: List[str] = []
        for idx, entry in enumerate(entries, start=1):
            clean_text = "\n".join(strip_subtitle_markup(line) for line in entry["lines"])
            srt_blocks.append(
                f"{idx}\n"
                f"{self._format_srt_time(entry['start'])} --> {self._format_srt_time(entry['end'])}\n"
                f"{clean_text}"
            )
        srt_file.write_text("\n\n".join(srt_blocks) + ("\n" if srt_blocks else ""), encoding="utf-8")

        # 2. Styled 16:9 ASS (large mobile-legible 70px at 1080p with generous 6.5% side margins)
        font_size = max(48, round(self.height * 0.065))    # ~70px at 1080p (~22-24 CJK chars per line)
        margin_v = max(28, round(self.height * 0.036))     # ~39px bottom breathing room
        margin_lr = max(80, round(self.width * 0.065))     # ~125px left/right breathing room (1670px safe width)
        outline_px = max(3.0, round(self.height * 0.0036, 2))
        shadow_px = max(2.0, round(self.height * 0.0022, 2))

        ass_header = "\n".join(
            [
                "[Script Info]",
                "ScriptType: v4.00+",
                f"PlayResX: {self.width}",
                f"PlayResY: {self.height}",
                "WrapStyle: 0",
                "ScaledBorderAndShadow: yes",
                "",
                "[V4+ Styles]",
                "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
                "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
                "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
                (
                    f"Style: Default,{self.font_name},{font_size},{ASS_PLAIN_COLOR},&H000000FF&,"
                    f"{ASS_OUTLINE_COLOR},{ASS_SHADOW_COLOR},-1,0,0,0,100,100,1.5,0,1,{outline_px},{shadow_px},2,"
                    f"{margin_lr},{margin_lr},{margin_v},1"
                ),
                "",
                "[Events]",
                "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
            ]
        )

        dialogue_lines: List[str] = []
        for entry in entries:
            styled_text = format_ass_styled_lines(entry["lines"])
            dialogue_lines.append(
                f"Dialogue: 0,{self._format_ass_time(entry['start'])},{self._format_ass_time(entry['end'])},"
                f"Default,,0,0,0,,{styled_text}"
            )

        ass_file.write_text(
            ass_header + "\n" + "\n".join(dialogue_lines) + "\n",
            encoding="utf-8-sig",
        )
        return str(srt_file), str(ass_file)

    @staticmethod
    def _format_srt_time(seconds: float) -> str:
        total_ms = max(0, int(round(seconds * 1000)))
        hours, rem = divmod(total_ms, 3_600_000)
        minutes, rem = divmod(rem, 60_000)
        secs, ms = divmod(rem, 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"

    @staticmethod
    def _format_ass_time(seconds: float) -> str:
        total_cs = max(0, int(round(seconds * 100)))
        hours, rem = divmod(total_cs, 360_000)
        minutes, rem = divmod(rem, 6_000)
        secs, cs = divmod(rem, 100)
        return f"{hours}:{minutes:02d}:{secs:02d}.{cs:02d}"
