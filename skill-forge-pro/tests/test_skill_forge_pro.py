#!/usr/bin/env python3
"""Unit and adversarial regression tests for skill-forge-pro v2.1.0 (stdlib unittest)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import overfit_audit  # noqa: E402
import package_skill  # noqa: E402
import review_requirements  # noqa: E402
import rework_ledger  # noqa: E402
import scaffold_skill  # noqa: E402
import score_triggers  # noqa: E402
import trigger_matrix  # noqa: E402
import validate_skill  # noqa: E402
from evaluation_common import validate_eval_set  # noqa: E402


def _run_script(script_name: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPTS_DIR / script_name), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class SkillForgeProTests(unittest.TestCase):
    def test_self_passes_strictest_validation_and_license_readme_hygiene(self) -> None:
        report = validate_skill.audit_skill(
            SKILL_ROOT,
            public=True,
            weak_model=True,
            universal=True,
            anti_overfit=True,
        )
        self.assertEqual(
            [],
            [f"{d.severity}:{d.code}:{d.path}:{d.line}:{d.message}" for d in report.diagnostics],
        )
        self.assertTrue(report.passed(strict=True))
        lic = (SKILL_ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("Copyright (c) 2026 oil-oil", lic)
        readme = (SKILL_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("your-org", readme)

    def test_validator_catches_personal_paths_secrets_and_missing_boundaries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad-skill"
            bad.mkdir()
            dyn_personal = "/" + "Users" + "/demo_owner/project"
            dyn_secret = "sk-" + "a" * 28
            (bad / "SKILL.md").write_text(
                "---\n"
                "name: bad-skill\n"
                "description: 处理表格导出。\n"
                "---\n\n"
                f"# bad-skill\n\n读取 {dyn_personal} 并使用 token={dyn_secret}。\n",
                encoding="utf-8",
            )
            report = validate_skill.audit_skill(bad, weak_model=True, universal=True)
            codes = {item.code for item in report.diagnostics}
            self.assertIn("content.personal-path", codes)
            self.assertIn("security.embedded-secret", codes)
            self.assertIn("trigger.positive-boundary", codes)
            self.assertIn("trigger.negative-boundary", codes)
            self.assertFalse(report.passed(strict=True))

    def test_trigger_matrix_collaborative_mention_does_not_clear_overlap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a_dir = root / "sort-alpha"
            b_dir = root / "sort-zeta"
            a_dir.mkdir()
            b_dir.mkdir()

            (a_dir / "SKILL.md").write_text(
                "---\n"
                "name: sort-alpha\n"
                'description: "Sort and deduplicate JSON configuration keys in local workspaces. Use when the user asks to sort JSON config files. Do not use for YAML migrations."\n'
                "---\n\n# sort-alpha\n\nBody.\n",
                encoding="utf-8",
            )
            # Collaborative mention ("Works alongside sort-alpha") MUST NOT clear overlap!
            (b_dir / "SKILL.md").write_text(
                "---\n"
                "name: sort-zeta\n"
                'description: "Sort and validate JSON configuration keys in local workspaces. Use when the user asks to sort or check JSON config files. Works alongside sort-alpha. Do not use for SQL schemas."\n'
                "---\n\n# sort-zeta\n\nBody.\n",
                encoding="utf-8",
            )

            report, _ = trigger_matrix.analyze_matrix([root], warn_threshold=0.25)
            self.assertEqual(10, report.exit_code)
            self.assertEqual(1, len(report.candidates))
            cand = report.candidates[0]
            self.assertTrue(cand.collaborative_mention)
            self.assertFalse(cand.exclusive_boundary)
            self.assertEqual("warn", cand.severity)

            # Test --focus on the SECOND item (sort-zeta) + --emit-pairs compatibility with score_triggers.py
            pairs_file = root / "zeta-triggers.json"
            proc_emit = _run_script(
                "trigger_matrix.py",
                str(root),
                "--focus",
                "sort-zeta",
                "--warn-threshold",
                "0.25",
                "--emit-pairs",
                str(pairs_file),
            )
            self.assertEqual(10, proc_emit.returncode, proc_emit.stderr)
            emitted = json.loads(pairs_file.read_text(encoding="utf-8"))
            self.assertEqual("sort-zeta", emitted["skill_name"])
            self.assertEqual(2, len(emitted["cases"]))
            for case in emitted["cases"]:
                self.assertEqual({"id", "query", "should_trigger"}, set(case.keys()))
                self.assertNotIn("sort-alpha", case["query"].lower())
                self.assertNotIn("sort-zeta", case["query"].lower())

            # Feed emitted file DIRECTLY into score_triggers.py (non-strict mode since 2 cases < 8)
            zeta_desc = "Sort and validate JSON configuration keys in local workspaces. Use when the user asks to sort or check JSON config files. Works alongside sort-alpha. Do not use for SQL schemas."
            res_file = root / "zeta-results.json"
            res_file.write_text(
                json.dumps(
                    {
                        "skill_name": "sort-zeta",
                        "description": zeta_desc,
                        "cases": [
                            {"id": c["id"], "trials": [c["should_trigger"], c["should_trigger"], c["should_trigger"]]}
                            for c in emitted["cases"]
                        ],
                    }
                ),
                encoding="utf-8",
            )
            scored = score_triggers.score_triggers(
                pairs_file, res_file, b_dir, strict=False, phase="train"
            )
            self.assertEqual("sort-zeta", scored["skill_name"])

            # Now change to a genuine exclusive delegation ("Do not use for raw key sorting; defer to sort-alpha")
            (b_dir / "SKILL.md").write_text(
                "---\n"
                "name: sort-zeta\n"
                'description: "Validate JSON configuration schema types in local workspaces. Use when the user asks to validate JSON config types. Do not use for sorting keys; defer to sort-alpha."\n'
                "---\n\n# sort-zeta\n\nBody.\n",
                encoding="utf-8",
            )
            rep_excl, _ = trigger_matrix.analyze_matrix([root], warn_threshold=0.20)
            self.assertEqual(0, rep_excl.exit_code)
            self.assertTrue(rep_excl.candidates[0].exclusive_boundary)
            self.assertEqual("info", rep_excl.candidates[0].severity)

    def test_missing_roots_or_missing_case_files_fail_fast_with_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing_dir = Path(tmp) / "does-not-exist"
            p_mat = _run_script("trigger_matrix.py", str(missing_dir))
            self.assertEqual(2, p_mat.returncode)

            p_of_dir = _run_script("overfit_audit.py", str(missing_dir))
            self.assertEqual(2, p_of_dir.returncode)

            p_of_cf = _run_script(
                "overfit_audit.py",
                str(SKILL_ROOT),
                "--case-file",
                str(missing_dir / "missing-case.md"),
            )
            self.assertEqual(2, p_of_cf.returncode)

    def test_overfit_audit_distinguishes_unchecked_and_catches_duplicate_evals(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sk = root / "dup-eval-skill"
            (sk / "evals").mkdir(parents=True)
            (sk / "SKILL.md").write_text(
                "---\n"
                "name: dup-eval-skill\n"
                'description: "检查只读配置。当用户要求只读检查配置文件时使用；不用于修改生产配置。"\n'
                "---\n\n# dup-eval-skill\n\n只读检查配置并输出结果。\n",
                encoding="utf-8",
            )
            # Repeat the exact same prompt 3 times!
            same_prompt = "请只读检查当前目录的配置文件并停在报告处，不要改文件。"
            (sk / "evals" / "evals.json").write_text(
                json.dumps(
                    {
                        "skill_name": "dup-eval-skill",
                        "evals": [
                            {
                                "id": idx,
                                "name": f"case-{idx}",
                                "prompt": same_prompt,
                                "expected_output": "只读输出报告并停止。",
                                "files": [],
                                "expectations": ["零文件修改"],
                            }
                            for idx in (1, 2, 3)
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            rep = overfit_audit.run_overfit_audit(sk)
            self.assertEqual(10, rep.exit_code)
            self.assertEqual("UNCHECKED_NO_CASE_FILE", rep.gate_status["gate1_source_fingerprint"])
            self.assertEqual("UNCHECKED_NO_JUDGE_OR_CASES", rep.gate_status["gate3_judge_leakage"])
            codes = {f.code for f in rep.findings}
            self.assertIn("overfit.duplicate-eval-prompts", codes)
            self.assertIn("overfit.insufficient-distinct-evals", codes)

    def test_overfit_audit_catches_case_fingerprints_and_rubric_leakage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sk = root / "sample-ui"
            (sk / "references").mkdir(parents=True)
            (sk / "evals").mkdir(parents=True)

            case_note = root / "raw-rework.md"
            case_note.write_text(
                "返工记录：修复 checkout_drawer_v2.tsx 在 https://internal.example.org/pay 下的遮挡。",
                encoding="utf-8",
            )
            (sk / "SKILL.md").write_text(
                "---\n"
                "name: sample-ui\n"
                "description: 审计前端布局。当用户要求检查界面布局时使用；不用于后端接口开发。\n"
                "---\n\n"
                "# sample-ui\n\n检查 checkout_drawer_v2.tsx，详见 [评审标尺](references/reviewer-rubric.md)。\n",
                encoding="utf-8",
            )
            leaked_phrase = "在春季摄影展购票抽屉里核对潮汐时刻表按钮"
            (sk / "references" / "reviewer-rubric.md").write_text(
                f"# 评审标尺\n\n必须{leaked_phrase}是否对齐。\n",
                encoding="utf-8",
            )
            (sk / "evals" / "evals.json").write_text(
                json.dumps(
                    {
                        "skill_name": "sample-ui",
                        "evals": [
                            {
                                "id": 1,
                                "name": "exhibit-ticket",
                                "prompt": f"请{leaked_phrase}并输出报告。",
                                "expected_output": "完成检查。",
                                "files": [],
                                "expectations": ["输出对齐结论"],
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            rep = overfit_audit.run_overfit_audit(sk, case_files=[case_note])
            self.assertEqual(20, rep.exit_code)
            codes = {f.code for f in rep.findings}
            self.assertIn("overfit.case-fingerprint", codes)
            self.assertIn("overfit.rubric-leakage", codes)

    def test_rework_ledger_rejects_string_false_and_protects_incomplete_or_token_saving_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "personal-space"
            rework_ledger.cmd_init(data_dir, dry_run=False)

            # 1) String "false" MUST raise ValueError (exit=2), NEVER coerce to True!
            bad_ablation = Path(tmp) / "bad_string_bool.json"
            bad_ablation.write_text(
                json.dumps(
                    {
                        "rules": [
                            {
                                "rule_id": "r-str",
                                "without_rule_passed": ["false", "false", "false"],
                                "with_rule_passed": [True, True, True],
                                "extra_tokens_mean": 100,
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            proc_bad = _run_script(
                "rework_ledger.py",
                "--data-dir",
                str(data_dir),
                "ratchet",
                "--ablation-results",
                str(bad_ablation),
            )
            self.assertEqual(2, proc_bad.returncode)

            # 2) Missing with_rule_passed, token-saving rule (-180 tokens), and true bloat (+340 tokens)
            good_ablation = Path(tmp) / "paired_ablation.json"
            good_ablation.write_text(
                json.dumps(
                    {
                        "rules": [
                            {
                                "rule_id": "missing-with-rule",
                                "without_rule_passed": [True, True, True],
                                "extra_tokens_mean": 120,
                            },
                            {
                                "rule_id": "saves-tokens-shortcut",
                                "without_rule_passed": [True, True, True],
                                "with_rule_passed": [True, True, True],
                                "extra_tokens_mean": -180,
                            },
                            {
                                "rule_id": "redundant-bloat",
                                "without_rule_passed": [True, True, True],
                                "with_rule_passed": [True, True, True],
                                "extra_tokens_mean": 340,
                            },
                            {
                                "rule_id": "prevents-failure",
                                "without_rule_passed": [True, False, True],
                                "with_rule_passed": [True, True, True],
                                "extra_tokens_mean": 80,
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            res = rework_ledger.evaluate_ratchet(data_dir, ablation_path=good_ablation)
            verdicts = {a["rule_id"]: a["verdict"] for a in res["ablations"]}
            self.assertEqual("INSUFFICIENT_EVIDENCE", verdicts["missing-with-rule"])
            self.assertEqual("KEEP_NO_OVERHEAD", verdicts["saves-tokens-shortcut"])
            self.assertEqual("REVIEW_FOR_ABLATION", verdicts["redundant-bloat"])
            self.assertEqual("KEEP_ACTIVE", verdicts["prevents-failure"])

    def test_full_lifecycle_scaffold_version_and_deterministic_package(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target, _ = scaffold_skill.create_skill(
                root,
                "order-csv-check",
                "按筛选条件核验并导出订单 CSV。当用户要求核对筛选范围并导出订单表格时使用；不用于销售预测或修改订单状态。",
                components={"scripts", "tests"},
                public=False,
                version="0.1.0",
            )
            (target / "SKILL.md").write_text(
                "---\n"
                "name: order-csv-check\n"
                'description: "按筛选条件核验并导出订单 CSV。当用户要求核对筛选范围并导出订单表格时使用；不用于销售预测或修改订单状态。"\n'
                "metadata:\n"
                '  version: "0.1.0"\n'
                "---\n\n"
                "# order-csv-check\n\n"
                "确认筛选范围后运行 `scripts/verify_ids.py` 读回核对 ID 集合；仅要求预览时列出字段即停止。\n",
                encoding="utf-8",
            )
            (target / "scripts" / "verify_ids.py").write_text(
                "print('verified')\n", encoding="utf-8"
            )

            proc_bump = _run_script("version_skill.py", str(target), "--bump", "minor", "--write")
            self.assertEqual(0, proc_bump.returncode)
            self.assertIn('version: "0.2.0"', (target / "SKILL.md").read_text(encoding="utf-8"))

            reqs = review_requirements.collect(target)
            self.assertEqual("needs-review", reqs["status"])

            out_a = root / "out_a"
            out_b = root / "out_b"
            _, sha_a, files_a = package_skill.package_skill(
                target, output_dir=out_a, strict=True, weak_model=True, universal=True
            )
            _, sha_b, files_b = package_skill.package_skill(
                target, output_dir=out_b, strict=True, weak_model=True, universal=True
            )
            self.assertEqual(sha_a, sha_b)
            self.assertEqual(files_a, files_b)


    def test_mixed_ablation_batch_reports_all_rules_in_one_pass_while_exiting_2_on_bad_type(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "space"
            mixed = Path(tmp) / "mixed_ablation.json"
            mixed.write_text(
                json.dumps(
                    {
                        "rules": [
                            {
                                "rule_id": "R1-saves-tokens",
                                "without_rule_passed": [True, True, True],
                                "with_rule_passed": [True, True, True],
                                "extra_tokens_mean": -380,
                            },
                            {
                                "rule_id": "R4-string-false",
                                "without_rule_passed": ["false", "false", "true"],
                                "with_rule_passed": [True, True, True],
                                "extra_tokens_mean": 55,
                            },
                            {
                                "rule_id": "R6-missing-with",
                                "without_rule_passed": [True, True, True],
                                "extra_tokens_mean": 140,
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            proc = _run_script(
                "rework_ledger.py",
                "--data-dir",
                str(data_dir),
                "--json",
                "ratchet",
                "--ablation-results",
                str(mixed),
            )
            self.assertEqual(2, proc.returncode)
            payload = json.loads(proc.stdout)
            verdicts = {item["rule_id"]: item["verdict"] for item in payload["ablations"]}
            self.assertEqual("KEEP_NO_OVERHEAD", verdicts["R1-saves-tokens"])
            self.assertEqual("INVALID_EVIDENCE", verdicts["R4-string-false"])
            self.assertEqual("INSUFFICIENT_EVIDENCE", verdicts["R6-missing-with"])

    def test_review_requirements_detects_cli_and_bearer_tokens_without_echoing_line_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sk = Path(tmp) / "podcast-pub"
            (sk / "scripts").mkdir(parents=True)
            secret_marker = "SUPER_SECRET_SENTINEL_9981"
            (sk / "SKILL.md").write_text(
                "---\nname: podcast-pub\ndescription: 发布音频。当用户要求上传播客时使用；不用于剪辑。\n---\n\n"
                "Run `python3 scripts/push.py --rss-token <USER_API_TOKEN>`\n",
                encoding="utf-8",
            )
            (sk / "scripts" / "push.py").write_text(
                f'print(f"Uploading with bearer {{token}} {secret_marker}")\n',
                encoding="utf-8",
            )
            collected = review_requirements.collect(sk)
            self.assertGreaterEqual(len(collected["signals"]["credentials"]), 2)
            serialized = json.dumps(collected, ensure_ascii=False)
            self.assertNotIn(secret_marker, serialized)


    def test_score_triggers_deduplicates_identical_positives_blocks_strict_inflation_and_prevents_split_leakage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "focus-skill"
            target.mkdir()
            desc = "清洗并校验本地多语言 JSON 键集合。当用户要求检查本地化 JSON 占位符时使用；不用于全站机器翻译。"
            (target / "SKILL.md").write_text(
                f"---\nname: focus-skill\ndescription: \"{desc}\"\n---\n\n# focus-skill\n\n正文。\n",
                encoding="utf-8",
            )
            # Reviewer counterexample: 8 neighbors -> 16 rows, where all 8 positives are the exact same sentence (with minor punctuation/space variations)
            cases = []
            res_cases = []
            for idx in range(1, 9):
                pos_id = f"overlap-{idx}-pos"
                neg_id = f"overlap-{idx}-neg"
                punct = "。" if idx % 2 == 0 else "！"
                spaces = " " * (idx % 3)
                cases.append(
                    {
                        "id": pos_id,
                        "query": f"请帮我完成这项工作：{spaces}清洗并校验本地多语言 JSON 键集合{punct}",
                        "should_trigger": True,
                    }
                )
                cases.append(
                    {
                        "id": neg_id,
                        "query": f"请帮我执行第 {idx} 种独立相邻任务：转换音频采样率并导出波形报告。",
                        "should_trigger": False,
                    }
                )
                res_cases.append({"id": pos_id, "trials": [True, True, True]})
                res_cases.append({"id": neg_id, "trials": [False, False, False]})

            eval_file = root / "eval_16.json"
            res_file = root / "res_16.json"
            eval_file.write_text(
                json.dumps({"skill_name": "focus-skill", "cases": cases}, ensure_ascii=False),
                encoding="utf-8",
            )
            res_file.write_text(
                json.dumps(
                    {"skill_name": "focus-skill", "description": desc, "cases": res_cases},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            # 1) --strict MUST reject because distinct positives == 1 (< 8), never reporting inflated 8/8!
            with self.assertRaisesRegex(ValueError, "去重后独立正反测试数量不足"):
                score_triggers.score_triggers(
                    eval_file, res_file, target, strict=True, phase="select"
                )

            # 2) Non-strict mode MUST collapse the 8 positives into 1 distinct positive placed in EITHER train OR holdout, NEVER both!
            train_rep = score_triggers.score_triggers(
                eval_file, res_file, target, strict=False, phase="train"
            )
            holdout_rep = score_triggers.score_triggers(
                eval_file, res_file, target, strict=False, phase="select"
            )
            self.assertEqual(16, train_rep["raw_case_count"])
            self.assertEqual(9, train_rep["distinct_case_count"])
            self.assertEqual(7, train_rep["deduplicated_cases"])
            train_pos = [c for c in train_rep["cases"] if c["should_trigger"]]
            hold_pos = [c for c in holdout_rep["cases"] if c["should_trigger"]]
            self.assertEqual(1, len(train_pos) + len(hold_pos))
            self.assertEqual(
                9,
                train_rep["summary"]["train"]["cases"]
                + holdout_rep["summary"]["holdout"]["cases"],
            )

            # 3) Also verify trigger_matrix --emit-pairs across multiple neighbors never emits duplicate positive rows
            for idx in range(1, 5):
                nb = root / f"neighbor-{idx}"
                nb.mkdir()
                (nb / "SKILL.md").write_text(
                    f"---\nname: neighbor-{idx}\n"
                    f'description: "校验本地多语言 JSON 配置与第 {idx} 类字段结构。当用户要求检查多语言 JSON 第 {idx} 类字段时使用；不用于音频剪辑。"\n---\n\n# nb\n',
                    encoding="utf-8",
                )
            emitted_path = root / "emitted.json"
            proc = _run_script(
                "trigger_matrix.py",
                str(root),
                "--focus",
                "focus-skill",
                "--warn-threshold",
                "0.15",
                "--emit-pairs",
                str(emitted_path),
            )
            self.assertEqual(10, proc.returncode)
            emitted_data = json.loads(emitted_path.read_text(encoding="utf-8"))
            norm_qs = [
                score_triggers.normalize_trigger_query(c["query"])
                for c in emitted_data["cases"]
            ]
            self.assertEqual(len(norm_qs), len(set(norm_qs)))

    def test_score_triggers_rejects_conflicting_labels_on_normalized_duplicate_query(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sk = root / "conflict-skill"
            sk.mkdir()
            desc = "整理会议纪要。当用户要求整理会议纪要时使用；不用于录音转写。"
            (sk / "SKILL.md").write_text(
                f"---\nname: conflict-skill\ndescription: \"{desc}\"\n---\n\n# conflict-skill\n",
                encoding="utf-8",
            )
            eval_file = root / "conflict_eval.json"
            res_file = root / "conflict_res.json"
            eval_file.write_text(
                json.dumps(
                    {
                        "skill_name": "conflict-skill",
                        "cases": [
                            {"id": "c1", "query": "请帮我整理这份会议纪要。", "should_trigger": True},
                            {"id": "c2", "query": "请帮我整理这份会议纪要!", "should_trigger": False},
                            {"id": "c3", "query": "把音频转写成文字", "should_trigger": False},
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            res_file.write_text(
                json.dumps(
                    {
                        "skill_name": "conflict-skill",
                        "description": desc,
                        "cases": [
                            {"id": "c1", "trials": [True, True, True]},
                            {"id": "c2", "trials": [False, False, False]},
                            {"id": "c3", "trials": [False, False, False]},
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "标签冲突"):
                score_triggers.score_triggers(
                    eval_file, res_file, sk, strict=False, phase="train"
                )


if __name__ == "__main__":
    unittest.main()
