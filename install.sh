#!/usr/bin/env bash
set -euo pipefail

# 黎龙晓 (LLXiao · xiliab.online) 原创开源 AI Skills 安装器 v3.1
# 支持完整拉取多文件工程包（skill-forge-pro 26 文件 / ui-craft 7 文件）与单文件规范包
TARGET_DIR="${HOME}/.claude/skills"
MODE_NAME="Claude Code (~/.claude/skills)"
ONLY_SKILL=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --cursor)
      TARGET_DIR=".cursor/skills"
      MODE_NAME="Cursor (.cursor/skills)"
      shift
      ;;
    --codex)
      TARGET_DIR="${HOME}/.codex/skills"
      MODE_NAME="Codex (~/.codex/skills)"
      shift
      ;;
    --claude)
      TARGET_DIR="${HOME}/.claude/skills"
      MODE_NAME="Claude Code (~/.claude/skills)"
      shift
      ;;
    --skill)
      ONLY_SKILL="${2:-}"
      shift 2
      ;;
    *)
      ONLY_SKILL="$1"
      shift
      ;;
  esac
done

PROTO="https:"
HOST="xiliab.online"
BASE="${PROTO}//${HOST}/skills"

ALL_SKILLS=(
  "skill-forge-pro"
  "ui-craft"
  "aesthetic-slides"
  "motion-micro"
  "visual-styles"
  "product-hierarchy"
  "flow-tolerance"
  "product-architecture"
)

if [[ -n "${ONLY_SKILL}" ]]; then
  SKILLS=("${ONLY_SKILL}")
else
  SKILLS=("${ALL_SKILLS[@]}")
fi

install_one_skill() {
  local slug="$1"
  local files=()
  case "${slug}" in
    skill-forge-pro)
      files=(
        "LICENSE"
        "README.md"
        "SKILL.md"
        "evals/evals.json"
        "references/evaluation-and-triggers.md"
        "references/plan-compatibility-security.md"
        "references/product-and-architecture.md"
        "references/publishing-versioning-monetization.md"
        "references/review-remediation-overfit.md"
        "scripts/__init__.py"
        "scripts/aggregate_evaluation.py"
        "scripts/evaluation_common.py"
        "scripts/generate_review.py"
        "scripts/overfit_audit.py"
        "scripts/package_skill.py"
        "scripts/prepare_evaluation.py"
        "scripts/review_requirements.py"
        "scripts/rework_ledger.py"
        "scripts/scaffold_skill.py"
        "scripts/score_triggers.py"
        "scripts/skill_version.py"
        "scripts/snapshot_skill.py"
        "scripts/trigger_matrix.py"
        "scripts/validate_skill.py"
        "scripts/version_skill.py"
        "tests/test_skill_forge_pro.py"
      )
      ;;
    ui-craft)
      files=(
        "LICENSE"
        "README.md"
        "SKILL.md"
        "references/archetypes-and-css.md"
        "references/brownfield-integration.md"
        "scripts/audit_ui_craft.py"
        "tests/test_audit_ui_craft.py"
      )
      ;;
    *)
      files=("SKILL.md")
      ;;
  esac

  for rel in "${files[@]}"; do
    local dest="${TARGET_DIR}/${slug}/${rel}"
    mkdir -p "$(dirname "${dest}")"
    curl -fsSL "${BASE}/${slug}/${rel}" -o "${dest}"
  done
  echo "  ✓ xiliab/${slug} (${#files[@]} files) -> ${TARGET_DIR}/${slug}"
}

echo "✦ Installing xiliab Open Skills -> ${MODE_NAME}"
for slug in "${SKILLS[@]}"; do
  install_one_skill "${slug}"
done
