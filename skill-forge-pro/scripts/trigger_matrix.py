#!/usr/bin/env python3
"""按需辅助诊断：全库 description 词法重叠候选提醒与触发评测草稿生成器。

定位与边界：
1. 词法相似度仅用于从多个已装 Skill 中快速筛出“可能需要核对职责边界”的候选配对，绝不代替真实宿主路由评测；
2. 严格区分“协同提及（如 Works alongside X / 配合 X）”与“排他职责划界（如 不用于…交给 X / defer to X）”——协同提及不会消除重叠提醒；
3. `--emit-pairs` 要求显式指定 `--focus <target-skill>`，输出直接兼容 `score_triggers.py` 的评测集格式；生成的自然问句不含任何 Skill 名称或路由暗示，配对线索仅保存在 `metadata`。

退出码：0=未发现结构冲突或未划界高重叠候选，10=存在公式缺口或待人工复核的候选重叠对（WARN），20=同名冲突（BLOCK），2=输入路径或参数无效。
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

try:
    from .validate_skill import parse_frontmatter
except ImportError:
    from validate_skill import parse_frontmatter


SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", "dist", "skill-snapshot"}
STOPWORDS_EN = {
    "the", "and", "for", "with", "when", "use", "user", "users", "this", "that",
    "from", "into", "not", "only", "skill", "skills", "agent", "agents", "asks",
    "wants", "want", "do", "does", "or", "to", "of", "in", "on", "a", "an", "is",
    "are", "be", "by", "as", "can", "also", "works", "work", "alongside",
}
STOP_BIGRAMS_ZH = {
    "使用", "用户", "用于", "不用", "不要", "当用", "户要", "要求", "时使", "或者",
    "以及", "支持", "进行", "提供", "可以", "不是", "交给", "处理", "任务", "生成",
    "配合", "协同",
}
POSITIVE_MARKERS = ("使用", "触发", "当用户", "适用于", "use when", "when the user", "whenever")
NEGATIVE_MARKERS = ("不要", "不用于", "跳过", "交给", "转交", "仅在", "仅当", "do not", "don't use", "not for", "only when", "defer to", "defers to")
COLLABORATIVE_RE = re.compile(
    r"(?:works?\s+alongside|alongside|works?\s+with|together\s+with|paired\s+with|"
    r"combines?\s+with|companion\s+to|in\s+conjunction\s+with|"
    r"配合|搭配|协同|结合|联动|一起使用|并存)",
    re.IGNORECASE,
)
EXCLUSIVE_DELEGATION_RE = re.compile(
    r"(?:not\s+for|do\s+not\s+use|don't\s+use|defer(?:s)?\s+to|hand\s+off\s+to|"
    r"use\s+[a-z0-9-]+\s+instead|instead\s+of|skip\s+when|"
    r"不用于|不要用于|不用在|不接管|不负责|跳过|交给|转交|改用|由\s*[a-z0-9-]+\s*负责|已安装\s*[a-z0-9-]+\s*时)",
    re.IGNORECASE,
)
KEBAB_TOKEN_RE = re.compile(r"\b[a-z0-9]+(?:-[a-z0-9]+)+\b", re.IGNORECASE)


@dataclass
class SkillEntry:
    name: str
    description: str
    path: str
    positive_clause: str
    negative_clause: str
    features: set[str]
    exclusive_targets: set[str]
    collaborative_targets: set[str]


@dataclass
class OverlapCandidate:
    skill_a: str
    skill_b: str
    lexical_similarity: float
    shared_features: list[str]
    exclusive_boundary: bool
    collaborative_mention: bool
    severity: str  # "info" | "warn"
    reason: str


@dataclass
class MatrixReport:
    scanned_skills: int
    routing_note: str = "词法重叠仅作候选提醒，不能判定真实模型路由；修改触发说明后请通过宿主实测或 score_triggers.py 验证。"
    duplicate_names: list[str] = field(default_factory=list)
    formula_warnings: list[dict[str, object]] = field(default_factory=list)
    candidates: list[OverlapCandidate] = field(default_factory=list)

    @property
    def exit_code(self) -> int:
        if self.duplicate_names:
            return 20
        if self.formula_warnings or any(c.severity == "warn" for c in self.candidates):
            return 10
        return 0

    @property
    def verdict(self) -> str:
        code = self.exit_code
        return "BLOCK" if code == 20 else ("WARN" if code == 10 else "PASS")

    def to_dict(self) -> dict[str, object]:
        return {
            "verdict": self.verdict,
            "exit_code": self.exit_code,
            "scanned_skills": self.scanned_skills,
            "routing_note": self.routing_note,
            "duplicate_names": self.duplicate_names,
            "formula_warnings": self.formula_warnings,
            "candidates": [asdict(item) for item in self.candidates],
        }


def _split_clauses(description: str) -> tuple[str, str, list[str]]:
    clauses = [s.strip() for s in re.split(r"[。；.!?;]+", description) if s.strip()]
    pos_parts: list[str] = []
    neg_parts: list[str] = []
    for clause in clauses:
        if EXCLUSIVE_DELEGATION_RE.search(clause) and not COLLABORATIVE_RE.search(clause):
            neg_parts.append(clause)
        else:
            pos_parts.append(clause)
    return "；".join(pos_parts), "；".join(neg_parts), clauses


def _classify_mentions(description: str, self_name: str) -> tuple[set[str], set[str]]:
    """区分排他职责转交与协同配合提及；协同句绝不记为排他边界。"""
    exclusive: set[str] = set()
    collaborative: set[str] = set()
    sub_clauses = [s.strip() for s in re.split(r"[。；.!?;，,\n]+", description) if s.strip()]
    for sub in sub_clauses:
        tokens = {t.lower() for t in KEBAB_TOKEN_RE.findall(sub)} - {self_name.lower()}
        if not tokens:
            continue
        is_collab = bool(COLLABORATIVE_RE.search(sub))
        is_excl = bool(EXCLUSIVE_DELEGATION_RE.search(sub))
        if is_collab and not is_excl:
            collaborative |= tokens
        elif is_excl and not is_collab:
            exclusive |= tokens
        elif is_collab and is_excl:
            # 同一短分句既出现协同词又出现排除词时保守处理：记为协同提及，不自动豁免重叠提醒。
            collaborative |= tokens
    return exclusive, collaborative


def _extract_features(text: str) -> set[str]:
    features: set[str] = set()
    for word in re.findall(r"[a-z][a-z0-9_]{2,}", text.lower()):
        if word not in STOPWORDS_EN:
            features.add(f"en:{word}")
    for chunk in re.findall(r"[\u4e00-\u9fff]{2,}", text):
        for idx in range(len(chunk) - 1):
            bg = chunk[idx : idx + 2]
            if bg not in STOP_BIGRAMS_ZH:
                features.add(f"zh:{bg}")
    return features


def _cosine_binary(a: set[str], b: set[str]) -> tuple[float, list[str]]:
    if not a or not b:
        return 0.0, []
    shared = sorted(a & b)
    if not shared:
        return 0.0, []
    score = len(shared) / math.sqrt(len(a) * len(b))
    return round(score, 4), [item.split(":", 1)[1] for item in shared[:10]]


def discover_skills(roots: list[Path]) -> list[SkillEntry]:
    if not roots:
        raise ValueError("必须提供至少一个待扫描目录")
    entries: list[SkillEntry] = []
    seen_paths: set[Path] = set()
    for root in roots:
        expanded = root.expanduser()
        if not expanded.exists():
            raise ValueError(f"扫描路径不存在：{root}")
        resolved_root = expanded.resolve()
        if resolved_root.is_file():
            if resolved_root.name != "SKILL.md":
                raise ValueError(f"指定文件不是 SKILL.md：{root}")
            candidates = [resolved_root]
        elif (resolved_root / "SKILL.md").is_file():
            candidates = [resolved_root / "SKILL.md"]
        else:
            candidates = sorted(resolved_root.rglob("SKILL.md"), key=lambda p: p.as_posix())

        for skill_md in candidates:
            real_md = skill_md.resolve()
            if real_md in seen_paths:
                continue
            if any(part in SKIP_DIRS for part in real_md.parts):
                continue
            seen_paths.add(real_md)
            raw = real_md.read_text(encoding="utf-8", errors="replace")
            try:
                fm, _ = parse_frontmatter(raw)
            except ValueError:
                continue
            name = fm.get("name", "").strip() or real_md.parent.name
            desc = fm.get("description", "").strip()
            if not desc:
                continue
            pos, neg, _ = _split_clauses(desc)
            excl, collab = _classify_mentions(desc, name)
            cleaned_pos = KEBAB_TOKEN_RE.sub(" ", pos or desc)
            features = _extract_features(cleaned_pos)
            entries.append(
                SkillEntry(
                    name=name,
                    description=desc,
                    path=str(real_md.parent),
                    positive_clause=pos,
                    negative_clause=neg,
                    features=features,
                    exclusive_targets=excl,
                    collaborative_targets=collab,
                )
            )
    if not entries:
        raise ValueError("在指定路径下未找到任何含有效 frontmatter 的 SKILL.md")
    return entries


def _clean_capability_phrase(entry: SkillEntry, forbidden_names: set[str]) -> str:
    """剥离触发元话术与全部技能代号，生成不含答案暗示的自然任务短语。"""
    source = entry.positive_clause or entry.description
    first_sentence = re.split(r"[。；.!?;]+", source)[0].strip()
    text = first_sentence
    for name in sorted(forbidden_names, key=len, reverse=True):
        text = re.sub(re.escape(name), "", text, flags=re.IGNORECASE)
    text = KEBAB_TOKEN_RE.sub("", text)
    text = re.sub(
        r"^(?:当用户(?:要求|想要|希望|需要)?|适用于|用于|"
        r"use\s+when\s+(?:the\s+)?users?\s+(?:asks?|wants?|needs?)\s+to\s+|"
        r"use\s+for\s+|helps?\s+users?\s+)",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"(?:时使用|时触发|when\s+requested)\s*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip(" ，,、；;。.!?:：-")
    if not text:
        text = "处理当前目录中的目标材料并输出核对结果"
    return text


def _build_natural_query(entry: SkillEntry, all_names: set[str]) -> str:
    phrase = _clean_capability_phrase(entry, all_names)
    cjk = sum(1 for ch in phrase if "\u4e00" <= ch <= "\u9fff")
    if cjk >= max(2, len(phrase) // 5):
        return f"请帮我完成这项工作：{phrase}。"
    return f"Please help me with this task: {phrase}."


def build_focus_trigger_eval_set(
    entries: list[SkillEntry],
    candidates: list[OverlapCandidate],
    focus_skill: str,
) -> dict[str, object]:
    by_name = {e.name: e for e in entries}
    if focus_skill not in by_name:
        raise ValueError(f"未在扫描目录中找到 --focus 指定的技能：{focus_skill}")
    target_entry = by_name[focus_skill]
    all_names = {e.name.lower() for e in entries}

    try:
        from .score_triggers import normalize_trigger_query
    except ImportError:
        from score_triggers import normalize_trigger_query

    cases: list[dict[str, object]] = []
    pair_meta: list[dict[str, object]] = []
    seen_queries: dict[str, tuple[str, bool]] = {}
    pair_idx = 0
    for cand in candidates:
        if cand.severity != "warn":
            continue
        if focus_skill not in {cand.skill_a, cand.skill_b}:
            continue
        confuser_name = cand.skill_b if cand.skill_a == focus_skill else cand.skill_a
        confuser_entry = by_name[confuser_name]
        pair_idx += 1
        pos_query = _build_natural_query(target_entry, all_names)
        neg_query = _build_natural_query(confuser_entry, all_names)
        if normalize_trigger_query(pos_query) == normalize_trigger_query(neg_query):
            neg_query = neg_query.rstrip("。.") + f"（仅针对第 {pair_idx} 类相邻独立职责）。"

        pos_norm = normalize_trigger_query(pos_query)
        if pos_norm in seen_queries:
            pos_id = seen_queries[pos_norm][0]
        else:
            pos_id = f"overlap-{pair_idx}-pos"
            seen_queries[pos_norm] = (pos_id, True)
            cases.append({"id": pos_id, "query": pos_query, "should_trigger": True})

        neg_norm = normalize_trigger_query(neg_query)
        if neg_norm in seen_queries:
            neg_id = seen_queries[neg_norm][0]
        else:
            neg_id = f"overlap-{pair_idx}-neg"
            seen_queries[neg_norm] = (neg_id, False)
            cases.append({"id": neg_id, "query": neg_query, "should_trigger": False})

        pair_meta.append(
            {
                "positive_id": pos_id,
                "negative_id": neg_id,
                "confuser_skill": confuser_name,
                "lexical_similarity": cand.lexical_similarity,
                "shared_features": cand.shared_features,
            }
        )

    return {
        "skill_name": focus_skill,
        "cases": cases,
        "metadata": {
            "generator": "trigger_matrix.py",
            "warning": "此处为基于静态词法重叠生成的触发评测初稿，投入 score_triggers.py 严格评测前请补充真实用户原话至正反各至少 8 条。",
            "pairs": pair_meta,
        },
    }


def analyze_matrix(
    roots: list[Path],
    warn_threshold: float = 0.28,
    focus_skill: str | None = None,
) -> tuple[MatrixReport, list[SkillEntry]]:
    entries = discover_skills(roots)
    by_name_count: dict[str, int] = {}
    for entry in entries:
        by_name_count[entry.name] = by_name_count.get(entry.name, 0) + 1

    if focus_skill and focus_skill not in by_name_count:
        raise ValueError(f"未在扫描结果中找到 --focus 指定的技能：{focus_skill}")

    report = MatrixReport(scanned_skills=len(entries))
    report.duplicate_names = sorted(name for name, cnt in by_name_count.items() if cnt > 1)

    for entry in entries:
        if focus_skill and entry.name != focus_skill:
            continue
        low = entry.description.lower()
        cjk_count = sum(1 for ch in entry.description if "\u4e00" <= ch <= "\u9fff")
        soft_limit = 180 if cjk_count >= len(entry.description) * 0.3 else 320
        issues: list[str] = []
        if len(entry.description) > soft_limit:
            issues.append(f"长度 {len(entry.description)} 超过常驻路由推荐上限 {soft_limit}")
        if not any(m in low for m in POSITIVE_MARKERS):
            issues.append("缺正向触发信号（如“当用户…时使用”）")
        if not any(m in low for m in NEGATIVE_MARKERS):
            issues.append("缺反向排除或相邻转交边界（如“不用于…，交给…”）")
        if issues:
            report.formula_warnings.append(
                {"skill": entry.name, "path": entry.path, "issues": issues}
            )

    for i in range(len(entries)):
        for j in range(i + 1, len(entries)):
            a, b = entries[i], entries[j]
            if focus_skill and focus_skill not in {a.name, b.name}:
                continue
            sim, shared = _cosine_binary(a.features, b.features)
            collab = (
                b.name.lower() in a.collaborative_targets
                or a.name.lower() in b.collaborative_targets
            )
            excl = (
                b.name.lower() in a.exclusive_targets
                or a.name.lower() in b.exclusive_targets
            )
            if sim < warn_threshold and not collab:
                continue
            if excl and not collab:
                severity = "info"
                reason = "存在相邻词重叠，但已在反向边界中声明排他职责转交（仍建议抽样实测路由）"
            elif collab and not excl:
                severity = "warn"
                reason = "声明了协同配合（如 alongside / 配合），但缺少排他职责分界，高重叠请求下容易抢单"
            else:
                severity = "warn"
                reason = "候选词法重叠较高且未见显式排他边界；请人工核对职责是否正交并通过实测确认"

            report.candidates.append(
                OverlapCandidate(
                    skill_a=a.name,
                    skill_b=b.name,
                    lexical_similarity=sim,
                    shared_features=shared,
                    exclusive_boundary=excl and not collab,
                    collaborative_mention=collab,
                    severity=severity,
                    reason=reason,
                )
            )

    report.candidates.sort(
        key=lambda item: (-item.lexical_similarity, item.skill_a, item.skill_b)
    )
    return report, entries


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="扫描多技能 description 词法重叠候选并生成兼容 score_triggers.py 的评测草稿"
    )
    parser.add_argument(
        "roots",
        nargs="+",
        type=Path,
        help="一个或多个包含 Skill 的目录",
    )
    parser.add_argument("--focus", help="只聚焦检查与指定 skill-name 相关的候选对")
    parser.add_argument(
        "--warn-threshold",
        type=float,
        default=0.28,
        help="候选重叠提醒阈值（默认 0.28）",
    )
    parser.add_argument(
        "--emit-pairs",
        type=Path,
        help="将聚焦技能的候选混淆对导出为兼容 score_triggers.py 的 JSON 文件（须同时传 --focus）",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="输出 JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.emit_pairs and not args.focus:
            raise ValueError("使用 --emit-pairs 时必须同时指定 --focus <skill-name>，以匹配 score_triggers.py 格式")
        report, entries = analyze_matrix(
            args.roots,
            warn_threshold=args.warn_threshold,
            focus_skill=args.focus,
        )
        if args.emit_pairs and args.focus:
            payload = build_focus_trigger_eval_set(entries, report.candidates, args.focus)
            out_path = args.emit_pairs.expanduser().resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
                newline="\n",
            )
    except (ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.as_json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"候选重叠扫描结论：{report.verdict} (已扫描 {report.scanned_skills} 个 Skill, exit={report.exit_code})"
        )
        print(f"  注：{report.routing_note}")
        if report.duplicate_names:
            print("  [BLOCK] 发现同名 Skill 冲突：" + ", ".join(report.duplicate_names))
        for fw in report.formula_warnings:
            print(f"  [WARN] {fw['skill']}：{'；'.join(fw['issues'])}")
        for col in report.candidates:
            tag = col.severity.upper()
            state = (
                "已声明排他边界"
                if col.exclusive_boundary
                else ("仅协同提及/未排他" if col.collaborative_mention else "未声明边界")
            )
            shared = "、".join(col.shared_features[:6])
            print(
                f"  [{tag}] {col.skill_a} <-> {col.skill_b} (sim={col.lexical_similarity:.2f}, {state}) "
                f"共享词[{shared}] - {col.reason}"
            )
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
