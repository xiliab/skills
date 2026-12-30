#!/usr/bin/env python3
"""按需辅助工具：个人返工四元组台账与规则晋升/消融证据整理器。

采用「公开只读包 + 个人数据空间」分离存储（默认 `~/.skill-forge-pro`，支持 `--data-dir` 或 `SKILL_FORGE_HOME`）：
- 所有输出均为面向人工决策的整理建议，绝不自动改写或删除 Skill 规则；
- 消融建议严格校验成对的真实布尔数组（拒绝将字符串 `"false"` 或整数当成布尔值），缺少 `with_rule_passed` 或实测开销差值时一律标记为 `INSUFFICIENT_EVIDENCE`；当规则实际节省了 Token 或耗时（`extra_tokens_mean <= 0`）时标记为保留（`KEEP_NO_OVERHEAD`）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ENV_DATA_HOME = "SKILL_FORGE_HOME"
LEDGER_FILENAME = "rework-ledger.jsonl"
RULES_FILENAME = "rule-registry.json"
VALID_KINDS = {"deterministic", "semantic", "human"}


def resolve_data_dir(explicit: Path | None = None) -> Path:
    if explicit is not None:
        return explicit.expanduser().resolve()
    env_val = os.environ.get(ENV_DATA_HOME, "").strip()
    if env_val:
        return Path(env_val).expanduser().resolve()
    return (Path.home() / ".skill-forge-pro").resolve()


def _atomic_write_text(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent)
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.replace(tmp_path, target)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def _load_ledger(data_dir: Path) -> list[dict[str, Any]]:
    ledger_path = data_dir / LEDGER_FILENAME
    if not ledger_path.is_file():
        return []
    records: list[dict[str, Any]] = []
    for lineno, line in enumerate(
        ledger_path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            item = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise ValueError(f"台账 JSONL 损坏：{ledger_path}:{lineno}") from exc
        if isinstance(item, dict):
            records.append(item)
    return records


def _strict_bool_list(value: Any, field_name: str, rule_id: str) -> list[bool] | None:
    """只接受真正的 JSON 布尔数组；字符串 'false'、数字 0/1 等一律报错拒绝。"""
    if value is None:
        return None
    if not isinstance(value, list):
        raise ValueError(f"规则 {rule_id!r} 的 {field_name} 必须是 JSON 布尔数组，实际为 {type(value).__name__}")
    out: list[bool] = []
    for idx, elem in enumerate(value):
        if type(elem) is not bool:
            raise ValueError(
                f"规则 {rule_id!r} 的 {field_name}[{idx}] 必须是真实布尔值 true/false，拒绝非布尔值：{elem!r}"
            )
        out.append(elem)
    return out


def _strict_number_or_none(value: Any, field_name: str, rule_id: str) -> float | None:
    if value is None:
        return None
    if type(value) is bool or not isinstance(value, (int, float)):
        raise ValueError(
            f"规则 {rule_id!r} 的 {field_name} 必须是数值，拒绝：{value!r}"
        )
    return float(value)


def cmd_init(data_dir: Path, dry_run: bool) -> dict[str, Any]:
    ledger_path = data_dir / LEDGER_FILENAME
    rules_path = data_dir / RULES_FILENAME
    planned = []
    if not ledger_path.exists():
        planned.append(str(ledger_path))
    if not rules_path.exists():
        planned.append(str(rules_path))
    if not dry_run:
        data_dir.mkdir(parents=True, exist_ok=True)
        if not ledger_path.exists():
            _atomic_write_text(ledger_path, "")
        if not rules_path.exists():
            _atomic_write_text(
                rules_path,
                json.dumps({"schema_version": 1, "rules": []}, ensure_ascii=False, indent=2)
                + "\n",
            )
    return {
        "status": "dry-run" if dry_run else "initialized",
        "data_dir": str(data_dir),
        "created_files": planned,
    }


def cmd_record(
    data_dir: Path,
    *,
    skill: str,
    pattern: str,
    trigger: str,
    bad_output: str,
    flip_evidence: str,
    counterexample: str,
    kind: str,
    dry_run: bool,
) -> dict[str, Any]:
    if kind not in VALID_KINDS:
        raise ValueError(f"kind 必须是 {', '.join(sorted(VALID_KINDS))} 之一")
    for field_name, val in [
        ("skill", skill),
        ("pattern", pattern),
        ("trigger", trigger),
        ("bad_output", bad_output),
        ("flip_evidence", flip_evidence),
        ("counterexample", counterexample),
    ]:
        if not val.strip():
            raise ValueError(f"{field_name} 不能为空；必须同时记录翻转证据与邻近反例")

    digest_input = "|".join(
        [
            skill.strip(),
            pattern.strip(),
            trigger.strip(),
            bad_output.strip(),
            flip_evidence.strip(),
            counterexample.strip(),
        ]
    )
    entry_id = hashlib.sha256(digest_input.encode("utf-8")).hexdigest()[:16]
    existing = _load_ledger(data_dir)
    if any(item.get("id") == entry_id for item in existing):
        return {
            "status": "duplicate-skipped",
            "id": entry_id,
            "skill": skill.strip(),
            "pattern": pattern.strip(),
        }

    entry = {
        "id": entry_id,
        "recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "skill": skill.strip(),
        "pattern": pattern.strip(),
        "kind": kind,
        "trigger": trigger.strip(),
        "bad_output": bad_output.strip(),
        "flip_evidence": flip_evidence.strip(),
        "counterexample": counterexample.strip(),
    }
    if not dry_run:
        cmd_init(data_dir, dry_run=False)
        updated = existing + [entry]
        text = "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in updated)
        _atomic_write_text(data_dir / LEDGER_FILENAME, text)
    return {
        "status": "dry-run" if dry_run else "recorded",
        "entry": entry,
    }


def _evaluate_single_ablation(rule: dict[str, Any]) -> dict[str, Any]:
    rule_id = str(rule.get("rule_id", "unknown"))
    location = str(rule.get("location", ""))
    without_trials = _strict_bool_list(rule.get("without_rule_passed"), "without_rule_passed", rule_id)
    with_trials = _strict_bool_list(rule.get("with_rule_passed"), "with_rule_passed", rule_id)
    token_delta = _strict_number_or_none(rule.get("extra_tokens_mean"), "extra_tokens_mean", rule_id)
    duration_delta = _strict_number_or_none(
        rule.get("extra_duration_ms_mean"), "extra_duration_ms_mean", rule_id
    )

    if (
        without_trials is None
        or with_trials is None
        or len(without_trials) < 3
        or len(with_trials) < 3
        or len(without_trials) != len(with_trials)
    ):
        return {
            "rule_id": rule_id,
            "location": location,
            "verdict": "INSUFFICIENT_EVIDENCE",
            "extra_tokens_mean": token_delta,
            "reason": "缺少等长且各至少 3 次的带规则/无规则成对布尔对照结果，保持现状（未验证）",
        }

    without_rate = sum(without_trials) / len(without_trials)
    with_rate = sum(with_trials) / len(with_trials)

    if with_rate > without_rate or not all(without_trials):
        return {
            "rule_id": rule_id,
            "location": location,
            "verdict": "KEEP_ACTIVE",
            "extra_tokens_mean": token_delta,
            "reason": f"摘除规则后通过率 {without_rate:.0%}（带规则 {with_rate:.0%}），存在质量保护作用，继续保留",
        }

    if with_rate < without_rate:
        return {
            "rule_id": rule_id,
            "location": location,
            "verdict": "REVIEW_FOR_ABLATION",
            "extra_tokens_mean": token_delta,
            "reason": f"带规则通过率（{with_rate:.0%}）反而低于无规则（{without_rate:.0%}），建议人工核查该规则是否造成负向干扰",
        }

    # 此时 without_trials 与 with_trials 均 100% 通过，必须核对真实成本差值
    if token_delta is None:
        return {
            "rule_id": rule_id,
            "location": location,
            "verdict": "INSUFFICIENT_EVIDENCE",
            "extra_tokens_mean": None,
            "reason": "两边均全数通过，但缺少实测 extra_tokens_mean 成本数据，暂不建议消融",
        }

    if token_delta <= 0 or (duration_delta is not None and duration_delta < 0):
        saved = abs(int(round(token_delta)))
        return {
            "rule_id": rule_id,
            "location": location,
            "verdict": "KEEP_NO_OVERHEAD",
            "extra_tokens_mean": token_delta,
            "reason": f"两边均全数通过，但带规则节省了约 {saved} Tokens（或缩短了耗时），减少了探索弯路，予以保留",
        }

    return {
        "rule_id": rule_id,
        "location": location,
        "verdict": "REVIEW_FOR_ABLATION",
        "extra_tokens_mean": token_delta,
        "reason": f"成对对照连续 {len(without_trials)} 次无规则亦 100% 通过，且带规则平均多耗 {int(round(token_delta))} Tokens；可人工复核是否精简",
    }


def evaluate_ratchet(
    data_dir: Path,
    *,
    skill: str | None = None,
    ablation_path: Path | None = None,
) -> dict[str, Any]:
    records = _load_ledger(data_dir)
    if skill:
        records = [r for r in records if r.get("skill") == skill]

    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for item in records:
        key = (str(item.get("skill", "")), str(item.get("pattern", "")))
        grouped.setdefault(key, []).append(item)

    promotions: list[dict[str, Any]] = []
    for (sk, pat), items in sorted(grouped.items()):
        count = len(items)
        kinds = [str(x.get("kind", "semantic")) for x in items]
        dominant_kind = max(set(kinds), key=kinds.count)
        latest = items[-1]
        if count == 1:
            action = "CANDIDATE_HOLD_IN_EVALS"
            guidance = "仅记录 1 次：建议先留作 evals 回归样例观察，暂不因单次个案扩写 SKILL.md"
        elif dominant_kind == "deterministic":
            action = "CANDIDATE_SCRIPT_CHECK"
            guidance = f"已记录 {count} 次且可精确判定：建议人工评估下沉为 scripts/ 检查与单测"
        elif dominant_kind == "human":
            action = "CANDIDATE_HUMAN_CHECKPOINT"
            guidance = f"已记录 {count} 次且属主观取舍：建议在关键节点交由用户确认，不写成死分支"
        else:
            action = "CANDIDATE_PRINCIPLE_REVIEW"
            guidance = f"已记录 {count} 次且属语义权衡：经人工核对正反例并确认无过拟合后，可提炼为简短判断依据"
        promotions.append(
            {
                "skill": sk,
                "pattern": pat,
                "occurrences": count,
                "kind": dominant_kind,
                "action": action,
                "flip_evidence": latest.get("flip_evidence", ""),
                "counterexample": latest.get("counterexample", ""),
                "guidance": guidance,
            }
        )

    ablations: list[dict[str, Any]] = []
    if ablation_path is not None:
        expanded_ab = ablation_path.expanduser()
        if not expanded_ab.exists() or not expanded_ab.is_file():
            raise ValueError(f"指定的 --ablation-results 文件不存在：{ablation_path}")
        ablation_data = json.loads(expanded_ab.read_text(encoding="utf-8"))
        if not isinstance(ablation_data, dict) or not isinstance(ablation_data.get("rules"), list):
            raise ValueError("ablation-results 顶层必须包含 rules 数组")
        for rule in ablation_data["rules"]:
            if not isinstance(rule, dict):
                raise ValueError("ablation-results.rules 元素必须是对象")
            if skill and rule.get("skill") and rule.get("skill") != skill:
                continue
            try:
                ablations.append(_evaluate_single_ablation(rule))
            except ValueError as exc:
                ablations.append(
                    {
                        "rule_id": str(rule.get("rule_id", "unknown")),
                        "location": str(rule.get("location", "")),
                        "verdict": "INVALID_EVIDENCE",
                        "extra_tokens_mean": None,
                        "reason": f"数据格式非法，禁止据此消融：{exc}",
                    }
                )

    has_invalid = any(item.get("verdict") == "INVALID_EVIDENCE" for item in ablations)
    return {
        "data_dir": str(data_dir),
        "skill_filter": skill,
        "advisory_only": True,
        "has_invalid_evidence": has_invalid,
        "total_records": len(records),
        "promotions": promotions,
        "ablations": ablations,
    }


def export_eval_candidates(data_dir: Path, skill: str) -> dict[str, Any]:
    records = [r for r in _load_ledger(data_dir) if r.get("skill") == skill]
    evals = []
    for idx, item in enumerate(records, start=1):
        evals.append(
            {
                "id": idx,
                "name": f"rework-{item['pattern']}-{item['id'][:6]}",
                "prompt": item["trigger"],
                "expected_output": f"依据最小证据（{item['flip_evidence']}）正确处理，且不在邻近反例（{item['counterexample']}）上误判。",
                "files": [],
                "expectations": [
                    f"避免历史坏结果：{item['bad_output']}",
                    f"核验翻转证据：{item['flip_evidence']}",
                ],
            }
        )
    return {"skill_name": skill, "evals": evals}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="按需返工台账与成对消融证据整理器")
    parser.add_argument("--data-dir", type=Path, help="个人数据目录（默认 ~/.skill-forge-pro）")
    parser.add_argument("--json", action="store_true", dest="as_json", help="输出 JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="初始化个人返工台账空间")
    p_init.add_argument("--dry-run", action="store_true", help="仅预览不写入")

    p_rec = sub.add_parser("record", help="登记一条返工四元组（触发、坏输出、翻转证据、邻近反例）")
    p_rec.add_argument("--skill", required=True, help="关联的 Skill 名称")
    p_rec.add_argument("--pattern", required=True, help="问题模式短标识（kebab-case）")
    p_rec.add_argument("--kind", choices=sorted(VALID_KINDS), default="semantic")
    p_rec.add_argument("--trigger", required=True, help="触发该问题的输入情境")
    p_rec.add_argument("--bad-output", required=True, help="差点放过的错误结果")
    p_rec.add_argument("--flip-evidence", required=True, help="决定改法的最小可核验依据")
    p_rec.add_argument("--counterexample", required=True, help="外观极像但绝不能照改的邻近反例")
    p_rec.add_argument("--dry-run", action="store_true", help="仅预览不写入")

    p_rat = sub.add_parser("ratchet", help="整理晋升候选与成对消融证据（仅人工参考，不自动改文件）")
    p_rat.add_argument("--skill", help="按单个 Skill 过滤")
    p_rat.add_argument("--ablation-results", type=Path, help="成对布尔对照与实测 Token 差值 JSON")
    p_rat.add_argument("--export-evals", type=Path, help="将台账导出为候选 evals.json")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    data_dir = resolve_data_dir(args.data_dir)
    try:
        if args.command == "init":
            payload = cmd_init(data_dir, dry_run=args.dry_run)
        elif args.command == "record":
            payload = cmd_record(
                data_dir,
                skill=args.skill,
                pattern=args.pattern,
                trigger=args.trigger,
                bad_output=args.bad_output,
                flip_evidence=args.flip_evidence,
                counterexample=args.counterexample,
                kind=args.kind,
                dry_run=args.dry_run,
            )
        else:
            payload = evaluate_ratchet(
                data_dir, skill=args.skill, ablation_path=args.ablation_results
            )
            if args.export_evals:
                if not args.skill:
                    raise ValueError("--export-evals 需要同时指定 --skill")
                candidates = export_eval_candidates(data_dir, args.skill)
                _atomic_write_text(
                    args.export_evals.expanduser().resolve(),
                    json.dumps(candidates, ensure_ascii=False, indent=2) + "\n",
                )
                payload["exported_evals"] = str(args.export_evals)
    except (ValueError, json.JSONDecodeError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        if args.command == "ratchet":
            print(f"返工与消融参考报告（数据空间：{payload['data_dir']}，记录数：{payload['total_records']}，仅供人工拍板）")
            for item in payload["promotions"]:
                print(
                    f"  [晋升候选:{item['action']}] {item['skill']}/{item['pattern']} "
                    f"(x{item['occurrences']}, {item['kind']}) -> {item['guidance']}"
                )
            for ab in payload["ablations"]:
                print(f"  [消融核对:{ab['verdict']}] {ab['rule_id']} ({ab['location']}) -> {ab['reason']}")
        else:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
    if isinstance(payload, dict) and payload.get("has_invalid_evidence"):
        print("ERROR: 存在非原生布尔或非法数值的消融记录（已标记 INVALID_EVIDENCE），请修正后再评。", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
