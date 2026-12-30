#!/usr/bin/env python3
"""按需辅助诊断：反过拟合静态证据检查器。

严格区分三种状态，不把“未提供比对材料”或“题面关键字命中”冒充为泛化已通过：
- `INVALID_INPUT` (exit=2)：目标 Skill 目录、SKILL.md 或显式传入的 `--case-file` 不存在/不可读；
- `UNCHECKED`：未传入 `--case-file` 原案记录，或包内不存在独立评审标尺文件，对应门禁如实标记为未检查；
- `PASS / WARN / BLOCK` (exit=0 / 10 / 20)：仅对实际完成比对的检查项给出结论；题库检查仅作为静态题面去重与多样性提示，绝不等同于留出集真机实测。
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable

try:
    from .evaluation_common import validate_eval_set
    from .validate_skill import parse_frontmatter
except ImportError:
    from evaluation_common import validate_eval_set
    from validate_skill import parse_frontmatter


RIGID_BAN_RE = re.compile(
    r"(?:严禁|绝对不要|一律不(?:得|准|允许|能)|永远不要|\bNEVER\b|\bMUST\s+NOT\b)",
    re.IGNORECASE,
)
CONDITIONAL_SCOPE_RE = re.compile(
    r"(?:当|若|如果|仅在|仅当|除非|除了|否则|遇到|涉及|处于|未经|未获|没有|缺少|冲突时|失败时|"
    r"\bwhen\b|\bif\b|\bunless\b|\bonly\b|\bexcept\b|\bwithout\b|\bbefore\b)",
    re.IGNORECASE,
)
SAFETY_EXEMPT_RE = re.compile(
    r"(?:密钥|凭据|密码|私钥|越权|外传|路径穿越|覆盖已有|伪造|编造|假造|"
    r"secret|token|password|credential|exfiltrat|overwrite|fabricat)",
    re.IGNORECASE,
)
RIGID_PIXEL_BAN_RE = re.compile(
    r"(?:严禁|禁止|一律|必须|永远).{0,18}\b\d+(?:\.\d+)?\s*(?:px|rem|vh|vw)\b",
    re.IGNORECASE,
)
JUDGE_FILE_RE = re.compile(
    r"(?:review|reviewer|judge|rubric|audit|blind|评审|盲审|标尺|打分)",
    re.IGNORECASE,
)
CJK_SEQ_RE = re.compile(r"[\u4e00-\u9fff]{6,}")


@dataclass(frozen=True)
class OverfitFinding:
    gate: str
    severity: str  # "warn" | "block"
    code: str
    message: str
    path: str | None = None
    line: int | None = None
    snippet: str | None = None


@dataclass
class OverfitReport:
    skill_path: str
    findings: list[OverfitFinding] = field(default_factory=list)
    gate_status: dict[str, str] = field(default_factory=dict)
    metrics: dict[str, int] = field(default_factory=dict)
    note: str = "本报告仅为静态过拟合线索与题面去重提示，不能证明规则在未见任务上已具备泛化能力。"

    def add(
        self,
        gate: str,
        severity: str,
        code: str,
        message: str,
        path: str | None = None,
        line: int | None = None,
        snippet: str | None = None,
    ) -> None:
        self.findings.append(
            OverfitFinding(gate, severity, code, message, path, line, snippet)
        )

    @property
    def exit_code(self) -> int:
        if any(item.severity == "block" for item in self.findings):
            return 20
        if any(item.severity == "warn" for item in self.findings):
            return 10
        return 0

    @property
    def verdict(self) -> str:
        code = self.exit_code
        if code == 20:
            return "BLOCK"
        if code == 10:
            return "WARN"
        if any(status.startswith("UNCHECKED") for status in self.gate_status.values()):
            return "PARTIAL_PASS"
        return "PASS"

    def to_dict(self) -> dict[str, object]:
        return {
            "skill_path": self.skill_path,
            "verdict": self.verdict,
            "exit_code": self.exit_code,
            "note": self.note,
            "gate_status": self.gate_status,
            "metrics": self.metrics,
            "findings": [asdict(item) for item in self.findings],
        }


def _iter_instruction_markdowns(root: Path) -> Iterable[Path]:
    skill_md = root / "SKILL.md"
    if skill_md.is_file():
        yield skill_md
    ref_dir = root / "references"
    if ref_dir.is_dir():
        for item in sorted(ref_dir.rglob("*.md"), key=lambda p: p.as_posix()):
            if item.is_file():
                yield item


def _strip_code_fences(text: str) -> list[tuple[int, str]]:
    in_fence = False
    visible: list[tuple[int, str]] = []
    for idx, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if not in_fence:
            visible.append((idx, line))
    return visible


def _cjk_ngrams(text: str, n: int = 8) -> set[str]:
    grams: set[str] = set()
    for match in CJK_SEQ_RE.finditer(text):
        chunk = match.group(0)
        if len(chunk) >= n:
            for idx in range(len(chunk) - n + 1):
                grams.add(chunk[idx : idx + n])
    return grams


def _latin_ngrams(text: str, n: int = 5) -> set[str]:
    tokens = re.findall(r"[a-z0-9]{2,}", text.lower())
    if len(tokens) < n:
        return set()
    return {" ".join(tokens[idx : idx + n]) for idx in range(len(tokens) - n + 1)}


def _extract_case_fingerprints(case_texts: list[str]) -> set[str]:
    tokens: set[str] = set()
    for text in case_texts:
        for url in re.findall(r"https?://[^\s)\]>\"']+", text):
            tokens.add(url.rstrip(".,;:"))
        for filename in re.findall(
            r"\b[A-Za-z0-9][\w.-]{3,}\.(?:tsx|jsx|vue|svelte|sql|csv|xlsx|pptx|mp4|srt)\b",
            text,
        ):
            tokens.add(filename)
    return {item for item in tokens if len(item) >= 8}


def _normalize_prompt(text: str) -> str:
    return re.sub(r"[\s\W_]+", "", text.lower(), flags=re.UNICODE)


def _count_distinct_prompts(eval_cases: list[dict[str, object]]) -> tuple[int, list[tuple[str, str]]]:
    """按归一化文本相似度对题面聚簇去重，防止同一道题复制三次混过题量检查。"""
    representatives: list[tuple[str, str]] = []
    duplicates: list[tuple[str, str]] = []
    for item in eval_cases:
        cid = str(item.get("id", ""))
        norm = _normalize_prompt(str(item.get("prompt", "")))
        if not norm:
            continue
        matched_id = None
        for rep_id, rep_norm in representatives:
            ratio = difflib.SequenceMatcher(None, norm, rep_norm, autojunk=False).ratio()
            if ratio >= 0.82:
                matched_id = rep_id
                break
        if matched_id is not None:
            duplicates.append((cid, matched_id))
        else:
            representatives.append((cid, norm))
    return len(representatives), duplicates


def _gate_1_source_fingerprint(
    root: Path,
    md_lines: dict[Path, list[tuple[int, str]]],
    case_texts: list[str],
    report: OverfitReport,
) -> None:
    fingerprints = _extract_case_fingerprints(case_texts)
    fp_hits = 0
    pixel_hits = 0
    for path, lines in md_lines.items():
        rel = path.relative_to(root).as_posix()
        for lineno, line in lines:
            for fp in fingerprints:
                if fp in line:
                    fp_hits += 1
                    report.add(
                        "gate1_source_fingerprint",
                        "block",
                        "overfit.case-fingerprint",
                        f"规则正文残留了返工原案的具体文件名或地址指纹：{fp}",
                        rel,
                        lineno,
                        line.strip()[:120],
                    )
            if RIGID_PIXEL_BAN_RE.search(line) and not CONDITIONAL_SCOPE_RE.search(line):
                pixel_hits += 1
                report.add(
                    "gate1_source_fingerprint",
                    "warn",
                    "overfit.rigid-pixel-threshold",
                    "存在无前置条件限定的像素死禁令；请确认是否跨视口通用，或补充触发条件",
                    rel,
                    lineno,
                    line.strip()[:120],
                )
    report.metrics["case_files_supplied"] = len(case_texts)
    report.metrics["fingerprint_hits"] = fp_hits
    report.metrics["rigid_pixel_hits"] = pixel_hits
    if fp_hits:
        report.gate_status["gate1_source_fingerprint"] = "FAIL"
    elif pixel_hits:
        report.gate_status["gate1_source_fingerprint"] = "WARN"
    elif not case_texts:
        report.gate_status["gate1_source_fingerprint"] = "UNCHECKED_NO_CASE_FILE"
    else:
        report.gate_status["gate1_source_fingerprint"] = "PASS"


def _gate_2_cross_form_fragility(
    root: Path,
    md_lines: dict[Path, list[tuple[int, str]]],
    report: OverfitReport,
) -> None:
    unconditioned = 0
    for path, lines in md_lines.items():
        rel = path.relative_to(root).as_posix()
        for lineno, line in lines:
            if not RIGID_BAN_RE.search(line):
                continue
            if SAFETY_EXEMPT_RE.search(line) or CONDITIONAL_SCOPE_RE.search(line):
                continue
            unconditioned += 1
            if unconditioned <= 6:
                report.add(
                    "gate2_cross_form",
                    "warn",
                    "overfit.unconditioned-ban",
                    "绝对禁令缺少触发前提条件，换到不同端或存量/新建模式时可能误伤合理做法",
                    rel,
                    lineno,
                    line.strip()[:120],
                )
    report.metrics["unconditioned_bans"] = unconditioned
    report.gate_status["gate2_cross_form"] = "WARN" if unconditioned else "PASS"


def _gate_3_judge_prompt_leakage(
    root: Path,
    md_texts: dict[Path, str],
    eval_cases: list[dict[str, object]],
    case_texts: list[str],
    report: OverfitReport,
) -> None:
    judge_files = [
        path
        for path in md_texts
        if path.name != "SKILL.md" and JUDGE_FILE_RE.search(path.name)
    ]
    source_blobs = [
        s for s in ([str(item.get("prompt", "")) for item in eval_cases] + case_texts) if s.strip()
    ]
    report.metrics["judge_files_checked"] = len(judge_files)
    if not judge_files or not source_blobs:
        report.metrics["rubric_leak_fragments"] = 0
        report.gate_status["gate3_judge_leakage"] = "UNCHECKED_NO_JUDGE_OR_CASES"
        return

    cjk_pool: set[str] = set()
    latin_pool: set[str] = set()
    for blob in source_blobs:
        cjk_pool |= _cjk_ngrams(blob, n=8)
        latin_pool |= _latin_ngrams(blob, n=5)

    generic_phrases = {
        "已确认缺陷合理取舍",
        "未验证风险分开报告",
        "客观约束与主观质量",
    }
    cjk_pool = {g for g in cjk_pool if not any(p in g for p in generic_phrases)}

    leaks = 0
    for path in judge_files:
        rel = path.relative_to(root).as_posix()
        text = md_texts[path]
        matched_cjk = sorted(_cjk_ngrams(text, n=8) & cjk_pool)
        matched_lat = sorted(_latin_ngrams(text, n=5) & latin_pool)
        if matched_cjk or matched_lat:
            leaks += len(matched_cjk) + len(matched_lat)
            sample = (matched_cjk + matched_lat)[0]
            report.add(
                "gate3_judge_leakage",
                "block",
                "overfit.rubric-leakage",
                f"独立评审文档与具体测试题面存在长片段重合（如“{sample}”），盲审标尺只能写通用维度",
                rel,
            )
    report.metrics["rubric_leak_fragments"] = leaks
    report.gate_status["gate3_judge_leakage"] = "FAIL" if leaks else "PASS"


def _gate_4_eval_diversity_hint(
    eval_cases: list[dict[str, object]],
    has_eval_file: bool,
    report: OverfitReport,
) -> None:
    raw_count = len(eval_cases)
    report.metrics["eval_cases_raw"] = raw_count
    if not has_eval_file or raw_count == 0:
        report.metrics["eval_cases_distinct"] = 0
        report.gate_status["gate4_eval_diversity_hint"] = "UNCHECKED_NO_EVALS"
        return

    distinct_count, duplicates = _count_distinct_prompts(eval_cases)
    report.metrics["eval_cases_distinct"] = distinct_count
    if duplicates:
        dup_desc = "、".join(f"#{cid}~#{rep}" for cid, rep in duplicates[:4])
        report.add(
            "gate4_eval_diversity_hint",
            "warn",
            "overfit.duplicate-eval-prompts",
            f"evals/evals.json 存在重复或高度相似题面（{dup_desc}），去重后独立题数仅 {distinct_count} 条",
            "evals/evals.json",
        )

    if distinct_count < 3:
        report.add(
            "gate4_eval_diversity_hint",
            "warn",
            "overfit.insufficient-distinct-evals",
            f"去重后独立评估任务仅 {distinct_count} 条，建议至少准备 3 条互不重复的常规、易错与边界任务",
            "evals/evals.json",
        )


    has_warn = any(f.gate == "gate4_eval_diversity_hint" for f in report.findings)
    report.gate_status["gate4_eval_diversity_hint"] = (
        "WARN" if has_warn else "STATIC_HINT_OK"
    )


def run_overfit_audit(
    skill_path: str | Path,
    case_files: list[Path] | None = None,
) -> OverfitReport:
    expanded_root = Path(skill_path).expanduser()
    if not expanded_root.exists() or not expanded_root.is_dir():
        raise ValueError(f"Skill 目录不存在或不是目录：{skill_path}")
    root = expanded_root.resolve()
    skill_md = root / "SKILL.md"
    if not skill_md.is_file():
        raise ValueError(f"目标目录缺少 SKILL.md：{root}")

    case_texts: list[str] = []
    for cf in case_files or []:
        expanded_cf = cf.expanduser()
        if not expanded_cf.exists() or not expanded_cf.is_file():
            raise ValueError(f"指定的 --case-file 不存在或不是文件：{cf}")
        text = expanded_cf.read_text(encoding="utf-8", errors="replace")
        if not text.strip():
            raise ValueError(f"指定的 --case-file 为空：{cf}")
        case_texts.append(text)

    report = OverfitReport(str(root))
    md_texts: dict[Path, str] = {}
    md_lines: dict[Path, list[tuple[int, str]]] = {}
    for md_path in _iter_instruction_markdowns(root):
        raw = md_path.read_text(encoding="utf-8", errors="replace")
        if md_path.name == "SKILL.md":
            try:
                _, body = parse_frontmatter(raw)
            except ValueError as exc:
                raise ValueError(f"SKILL.md frontmatter 无效：{exc}") from exc
            md_texts[md_path] = body
            md_lines[md_path] = _strip_code_fences(body)
        else:
            md_texts[md_path] = raw
            md_lines[md_path] = _strip_code_fences(raw)

    eval_cases: list[dict[str, object]] = []
    eval_path = root / "evals" / "evals.json"
    has_eval_file = eval_path.is_file()
    if has_eval_file:
        try:
            data = validate_eval_set(eval_path, allow_empty=True)
            eval_cases = list(data.get("evals", []))
        except ValueError as exc:
            report.add("gate4_eval_diversity_hint", "block", "evals.schema", str(exc), "evals/evals.json")

    _gate_1_source_fingerprint(root, md_lines, case_texts, report)
    _gate_2_cross_form_fragility(root, md_lines, report)
    _gate_3_judge_prompt_leakage(root, md_texts, eval_cases, case_texts, report)
    _gate_4_eval_diversity_hint(eval_cases, has_eval_file, report)
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="按需反过拟合静态证据检查器（退出码 0=通过/部分未检, 10=警告, 20=阻断, 2=输入无效）"
    )
    parser.add_argument("skill_path", type=Path, help="目标 Skill 目录")
    parser.add_argument(
        "--case-file",
        action="append",
        type=Path,
        default=[],
        help="提炼规则时参考的原始返工记录文件（传入不存在路径将立即报错 exit=2）",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="输出 JSON 报告")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report = run_overfit_audit(args.skill_path, case_files=args.case_file)
    except (ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.as_json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"反过拟合静态检查：{report.verdict} (exit={report.exit_code})")
        print(f"  注：{report.note}")
        for gate, status in report.gate_status.items():
            print(f"  - {gate}: {status}")
        for item in report.findings:
            loc = f"{item.path}:{item.line}" if item.path and item.line else (item.path or "")
            prefix = f"[{item.severity.upper()}] {item.code}"
            print(f"  {prefix} {loc} - {item.message}")
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
