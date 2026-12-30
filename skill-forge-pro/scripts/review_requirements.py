#!/usr/bin/env python3
"""收集 Review 与整改前必须人工核对的需求适用表线索（绝不回显原行文本以防凭据泄露）。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SKIP = {".git", "node_modules", "__pycache__", ".venv", "tests", "evals", "credential-ui", "dist"}


def collect(root: Path) -> dict[str, object]:
    root = root.expanduser().resolve()
    if not (root / "SKILL.md").is_file():
        raise ValueError("目标目录缺少 SKILL.md")

    signals: dict[str, list[dict[str, object]]] = {
        "credentials": [],
        "generation": [],
        "batch_or_destructive": [],
        "personal_data_space": [],
    }
    patterns = {
        "credentials": re.compile(
            r"API[ _-]?KEY|api_key|[A-Z0-9_]+_TOKEN|--[a-z0-9-]+-token\b|access_token|bearer\s+\{|client[ _-]?secret|密钥|令牌|credential_ref|keychain", re.I
        ),
        "generation": re.compile(
            r"imagegen|image_gen|生图|图片生成|视频生成|语音合成", re.I
        ),
        "batch_or_destructive": re.compile(
            r"批量|删除|覆盖|迁移|dry-run|plan\.json|run-state\.json|rm\s+-rf|unlink|shutil\.rmtree",
            re.I,
        ),
        "personal_data_space": re.compile(
            r"Path\.home\(\)|--data-dir|_HOME\b|个人数据空间|cases\.jsonl|ledger", re.I
        ),
    }

    for p in sorted(root.rglob("*"), key=lambda item: item.as_posix()):
        if (
            not p.is_file()
            or p.is_symlink()
            or any(part in SKIP for part in p.relative_to(root).parts)
        ):
            continue
        if p.suffix.lower() not in {".md", ".py", ".ts", ".js", ".mjs", ".sh", ".ps1"}:
            continue
        if p.stat().st_size > 1_000_000:
            continue
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        for number, line in enumerate(lines, 1):
            for name, pattern in patterns.items():
                if pattern.search(line):
                    signals[name].append(
                        {"file": p.relative_to(root).as_posix(), "line": number}
                    )

    component = root / "scripts" / "credential-ui"
    required = [
        "src/profile.ts",
        "src/server.ts",
        "src/run.ts",
        "public/app.js",
        "manifests/profiles.json",
        "tests/profile.test.ts",
    ]
    text = (root / "SKILL.md").read_text(encoding="utf-8")
    has_ci = (root / ".github" / "workflows").is_dir()

    return {
        "skill": str(root),
        "status": "needs-review",
        "signals": signals,
        "credential_component": {
            "present": component.is_dir(),
            "missing": [f for f in required if not (component / f).is_file()],
        },
        "setup_navigation": (
            "api-key-setup.md" in text
            or "credential-ui.md" in text
            or "plan-compatibility-security.md" in text
        ),
        "release_artifacts": {
            "has_ci_workflows": has_ci,
            "has_tests_dir": (root / "tests").is_dir(),
            "has_evals_json": (root / "evals" / "evals.json").is_file(),
        },
        "required_decisions": [
            "凭据入口与闭环是否适用；若复用现成安全入口，指明真实命令或系统凭据链路",
            "内置能力与外部付费/联网 API 并存时，默认是否零密钥可用、切换是否需确认",
            "高风险/批量写入是否具备无写入计划校验、dry-run、用户授权与独立状态恢复",
            "个人数据与运行时状态是否隔离在 Skill 只读目录之外（支持环境变量或 --data-dir）",
            "description、README 与仓库简介是否优先讲清任务、产物与反向边界",
            "仓库原有测试入口、CI、归档或哈希清单是否已同步复验",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill_path", type=Path, help="目标 Skill 目录")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(collect(args.skill_path), ensure_ascii=False, indent=2))
    except (ValueError, OSError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
