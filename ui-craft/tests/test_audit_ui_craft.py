#!/usr/bin/env python3
"""Self-contained unit tests for ui-craft's deterministic HTML/CSS auditor."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "audit_ui_craft.py"

SLOP_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>超级智能咖啡赋能商城</title>
  <style>
    body { font-family: Inter, Arial, system-ui, sans-serif; background: #0f172a; color: #fff; }
    .hero-pill { background: linear-gradient(135deg, #6366F1, #EC4899); border-radius: 999px; padding: 6px 16px; }
    h1 { font-size: 20px; }
    p { font-size: 16px; }
    .outer-card { border-radius: 24px; padding: 16px; border: 3px dashed #8b5cf6; }
    .inner-box { border-radius: 16px; padding: 12px; }
    .price { font-size: 22px; font-weight: bold; }
  </style>
</head>
<body>
  <span class="hero-pill">✨ 开启智能新体验 · 99.9%好评 · 爆卖10W+</span>
  <h1>尊享 AI 赋能精品咖啡豆</h1>
  <div class="outer-card">
    <div class="inner-box">
      <div class="feature">🚀 3秒极速出杯</div>
      <div class="feature">💡 智能选豆算法</div>
      <div class="feature">📊 全链路赋能看板</div>
      <div class="price">¥128.00</div>
    </div>
  </div>
</body>
</html>
"""

BROWNFIELD_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>砚台 · 独立器物志 Issue 09</title>
  <style>
    :root {
      --host-bg: #F6F4EF;
      --host-surface: #FFFFFF;
      --host-ink: #18181B;
      --host-accent: #0F62FE;
      --host-hairline: rgba(24, 24, 27, 0.10);
      --font-display: "Noto Serif SC", "Instrument Serif", Georgia, serif;
      --font-body: "PingFang SC", "Plus Jakarta Sans", sans-serif;
      --font-mono: "JetBrains Mono", ui-monospace, monospace;
    }
    body { font-family: var(--font-body); font-size: 15px; background: var(--host-bg); color: var(--host-ink); }
    h1 { font-family: var(--font-display); font-size: 42px; line-height: 1.15; }
    .atelier-card { border-radius: 20px; padding: 8px; background: var(--host-surface); border: 1px solid var(--host-hairline); }
    .atelier-card__inner { border-radius: 12px; padding: 16px; }
    .metric-num { font-family: var(--font-mono); font-variant-numeric: tabular-nums; font-size: 38px; }
  </style>
</head>
<body>
  <header>
    <span class="issue-code">ISSUE N° 09</span>
    <h1>把器物留在手边，把噪音留在门外。</h1>
  </header>
  <main class="atelier-card">
    <section class="atelier-card__inner">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="12" cy="12" r="9"/></svg>
      <p>沿用既有品牌设计系统色板与字体变量，不强行覆盖宿主品牌蓝。</p>
      <div class="metric-num">2,480.00</div>
      <button type="button" class="primary-cta">阅读本期档案</button>
    </section>
  </main>
</body>
</html>
"""


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPT_PATH), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class AuditUiCraftTest(unittest.TestCase):
    def test_slop_sample_fails_with_all_core_violations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "slop_coffee_shop.html"
            sample.write_text(SLOP_HTML, encoding="utf-8")
            proc = run_cli(str(sample), "--mode", "greenfield", "--json")
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["status"], "FAIL")
            rules = {item["rule"] for item in payload["violations"]}
            self.assertIn("ui.emoji-icon", rules)
            self.assertIn("style.neon-gradient", rules)
            self.assertIn("content.unattributed-metric", rules)
            self.assertIn("type.tabular-nums", rules)
            self.assertIn("type.heading-body-ratio", rules)
            self.assertIn("geom.concentric-radius", rules)
            self.assertIn("type.bare-font-stack", rules)

    def test_brownfield_sample_passes_and_preserves_host_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "brownfield_host_app.html"
            sample.write_text(BROWNFIELD_HTML, encoding="utf-8")
            proc = run_cli(str(sample), "--mode", "brownfield", "--json")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["status"], "PASS")
            self.assertEqual(payload["summary"]["errors"], 0)
            self.assertIn("--host-accent", payload["checks"]["host_tokens_preserved"])
            self.assertEqual(payload["checks"]["bare_font_stack"], "SKIPPED_BROWNFIELD")
            self.assertGreaterEqual(payload["checks"]["heading_body_ratio"]["ratio"], 2.4)

    def test_brownfield_system_ui_produces_zero_warnings(self) -> None:
        desktop_html = """<!doctype html>
<html lang="zh-CN">
<head>
  <style>
    :root { --host-surface: #1A1C20; --host-accent: #EE5A36; }
    body { font-family: system-ui, -apple-system, sans-serif; font-size: 14px; background: var(--host-surface); }
    h1 { font-size: 36px; }
    .num { font-variant-numeric: tabular-nums; }
  </style>
</head>
<body>
  <h1>桌面端宿主视图</h1>
  <div class="num">1,024</div>
</body>
</html>
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "desktop_host.html"
            path.write_text(desktop_html, encoding="utf-8")
            gf = run_cli(str(path), "--mode", "greenfield", "--json")
            bf = run_cli(str(path), "--mode", "brownfield", "--json")
            self.assertEqual(gf.returncode, 1)
            self.assertEqual(bf.returncode, 0, bf.stdout + bf.stderr)
            bf_payload = json.loads(bf.stdout)
            self.assertEqual(bf_payload["summary"]["errors"], 0)
            self.assertEqual(bf_payload["summary"]["warnings"], 0)

    def test_input_errors_return_exit_2(self) -> None:
        missing = run_cli("/nonexistent/does_not_exist.html")
        self.assertEqual(missing.returncode, 2)

        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "notes.txt"
            bad.write_text("hello", encoding="utf-8")
            proc = run_cli(str(bad))
            self.assertEqual(proc.returncode, 2)

    def test_cited_metric_and_radius_tolerance_pass(self) -> None:
        html = """<!doctype html>
<html lang="zh-CN">
<head>
  <style>
    :root { --font-display: "Noto Serif SC", serif; --font-body: "PingFang SC", sans-serif; }
    body { font-family: var(--font-body); font-size: 16px; }
    h1 { font-family: var(--font-display); font-size: 2.5rem; }
    .outer { border-radius: 22px; padding: 10px; }
    .inner { border-radius: 10px; }
    .metric { font-variant-numeric: tabular-nums; }
  </style>
</head>
<body>
  <h1>独立器物志</h1>
  <div class="outer">
    <div class="inner">
      <p data-source="2026 Q1 内部抽检">合格率 99.2%</p>
      <div class="metric">¥2,400.00</div>
    </div>
  </div>
</body>
</html>
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ok.html"
            path.write_text(html, encoding="utf-8")
            proc = run_cli(str(path), "--mode", "greenfield", "--json")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_standalone_css_file_detection(self) -> None:
        bad_css = """
        .pill { background: linear-gradient(90deg, #6366F1, #EC4899); }
        h1 { font-size: 24px; }
        body { font-size: 16px; }
        .price { font-weight: 700; }
        """
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.css"
            path.write_text(bad_css, encoding="utf-8")
            proc = run_cli(str(path), "--mode", "brownfield", "--json")
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            rules = {v["rule"] for v in json.loads(proc.stdout)["violations"]}
            self.assertIn("style.neon-gradient", rules)
            self.assertIn("type.heading-body-ratio", rules)
            self.assertIn("type.tabular-nums", rules)


if __name__ == "__main__":
    unittest.main()
