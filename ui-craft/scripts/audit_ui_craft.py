#!/usr/bin/env python3
"""Read-only deterministic HTML/CSS auditor for xiliab/ui-craft.

Checks (Python 3.10+ stdlib only):
  1. Emoji acting as UI icons (ERROR in greenfield & brownfield)
  2. Blue-purple / indigo-pink neon gradients (ERROR in greenfield & brownfield)
  3. Unattributed hype metrics such as 99.9% / 10W+ (ERROR in greenfield & brownfield)
  4. Missing font-variant-numeric: tabular-nums on numeric metrics (ERROR)
  5. Heading-to-body font-size ratio < 2.4x (ERROR when both sizes resolvable)
  6. Nested concentric border-radius mismatch |R_out - (R_in + P)| > 2px (ERROR)
  7. Bare default font stack without Display/Mono pairing (ERROR in greenfield only)

Exit codes:
  0: Compliant (no hard violations; warnings allowed)
  1: One or more hard violations detected
  2: Invalid input, unreadable file, or unsupported extension
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from typing import Iterable


SUPPORTED_SUFFIXES = {".html", ".htm", ".css"}
RATIO_THRESHOLD = 2.4
RADIUS_TOLERANCE_PX = 2.0

INDIGO_PURPLE_HEX = {
    "#6366f1",
    "#4f46e5",
    "#4338ca",
    "#7c3aed",
    "#6d28d9",
    "#8b5cf6",
    "#9333ea",
    "#a855f7",
    "#a78bfa",
    "#5b21b6",
}
PINK_MAGENTA_HEX = {
    "#ec4899",
    "#db2777",
    "#be185d",
    "#f472b6",
    "#e879f9",
    "#d946ef",
    "#c026d3",
    "#ff00ff",
    "#f43f5e",
}

DEFAULT_FONTS = {
    "inter",
    "arial",
    "helvetica",
    "system-ui",
    "-apple-system",
    "blinkmacsystemfont",
    "segoe ui",
    "sans-serif",
    "serif",
    "roboto",
}

METRIC_CLASS_HINTS = {
    "price",
    "metric",
    "kpi",
    "stat",
    "amount",
    "num",
    "number",
    "count",
    "total",
    "figure",
    "balance",
    "revenue",
    "rate",
}

SOURCE_HINTS = ("来源", "出处", "统计口径", "数据来源", "调研报告", "审计报告")

EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"  # Misc Symbols & Pictographs, Emoticons, Transport, etc.
    "\u2600-\u27BF"          # Misc symbols & Dingbats (includes ✨ U+2728, ⚡ U+26A1, etc.)
    "]"
)

UNATTRIBUTED_METRIC_RE = re.compile(
    r"(?<!\d)(?:99\.\d{1,2}\s*%|100\s*%(?=\s*(?:好评|满意|推荐|通过|靠谱|纯|正品))|\d+(?:\.\d+)?\s*[wW万]\s*\+|\d{3,}\s*\+\s*(?:好评|爆卖|客户|用户|销量))",
)

CURRENCY_OR_LARGE_NUM_RE = re.compile(
    r"(?:[¥$€£]\s*\d[\d,]*(?:\.\d+)?|\b\d{1,3}(?:,\d{3})+\.\d{2}\b)"
)

STYLE_BLOCK_RE = re.compile(r"<style\b[^>]*>(.*?)</style>", re.IGNORECASE | re.DOTALL)
CSS_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
CSS_RULE_RE = re.compile(r"([^{}]+)\{([^{}]*)\}", re.DOTALL)
HEX_COLOR_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b")
GRADIENT_RE = re.compile(r"(?:linear|radial|conic)-gradient\s*\(([^;{}]+)\)", re.IGNORECASE)
LENGTH_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*(px|rem|em)?\s*$", re.IGNORECASE)


@dataclass
class Finding:
    rule: str
    severity: str  # "ERROR" | "WARN"
    message: str
    evidence: str
    line: int | None = None


@dataclass
class DOMNode:
    tag: str
    attrs: dict[str, str]
    line: int
    parent: "DOMNode | None" = None
    children: list["DOMNode"] = field(default_factory=list)
    texts: list[tuple[int, str]] = field(default_factory=list)

    @property
    def classes(self) -> set[str]:
        raw = self.attrs.get("class", "")
        return {c.strip() for c in raw.split() if c.strip()}

    @property
    def elem_id(self) -> str:
        return self.attrs.get("id", "").strip()

    def full_text(self) -> str:
        parts = [t for _, t in self.texts]
        for child in self.children:
            parts.append(child.full_text())
        return " ".join(p for p in parts if p).strip()


class TreeBuilder(HTMLParser):
    VOID_TAGS = {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = DOMNode(tag="document", attrs={}, line=1)
        self.stack: list[DOMNode] = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        line, _ = self.getpos()
        attr_map = {k.lower(): (v if v is not None else "") for k, v in attrs}
        node = DOMNode(tag=tag.lower(), attrs=attr_map, line=line, parent=self.stack[-1])
        self.stack[-1].children.append(node)
        if tag.lower() not in self.VOID_TAGS:
            self.stack.append(node)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        for idx in range(len(self.stack) - 1, 0, -1):
            if self.stack[idx].tag == t:
                del self.stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        if not data or not data.strip():
            return
        line, _ = self.getpos()
        self.stack[-1].texts.append((line, data.strip()))


def normalize_hex(value: str) -> str:
    h = value.lower()
    if len(h) == 4:  # #rgb -> #rrggbb
        return "#" + "".join(ch * 2 for ch in h[1:])
    if len(h) >= 7:
        return h[:7]
    return h


def parse_length_px(raw: str, base_px: float = 16.0) -> float | None:
    m = LENGTH_RE.match(raw.strip())
    if not m:
        return None
    num = float(m.group(1))
    unit = (m.group(2) or "px").lower()
    if unit == "px":
        return num
    if unit in {"rem", "em"}:
        return num * base_px
    return None


def parse_padding_min_px(raw: str, base_px: float = 16.0) -> float | None:
    tokens = [t for t in raw.strip().split() if t]
    if not tokens:
        return None
    vals: list[float] = []
    for tok in tokens[:4]:
        v = parse_length_px(tok, base_px=base_px)
        if v is None:
            return None
        vals.append(v)
    return min(vals)


def parse_border_radius_px(raw: str, base_px: float = 16.0) -> float | None:
    first_part = raw.split("/")[0].strip()
    tokens = [t for t in first_part.split() if t]
    if not tokens:
        return None
    val = parse_length_px(tokens[0], base_px=base_px)
    if val is None or val >= 999:
        return None
    return val


def parse_declarations(body: str) -> dict[str, str]:
    decls: dict[str, str] = {}
    for item in body.split(";"):
        if ":" not in item:
            continue
        prop, val = item.split(":", 1)
        prop = prop.strip().lower()
        val = val.strip()
        if prop and val:
            decls[prop] = val
    return decls


def parse_css_rules(css_text: str, line_offset: int = 0) -> list[tuple[str, dict[str, str], int]]:
    cleaned = CSS_COMMENT_RE.sub(lambda m: "\n" * m.group(0).count("\n"), css_text)
    rules: list[tuple[str, dict[str, str], int]] = []
    for m in CSS_RULE_RE.finditer(cleaned):
        selector_raw = m.group(1).strip()
        body_raw = m.group(2)
        line_no = line_offset + cleaned[: m.start()].count("\n") + 1
        decls = parse_declarations(body_raw)
        if not decls:
            continue
        for sel in selector_raw.split(","):
            s = sel.strip()
            if s:
                rules.append((s, decls, line_no))
    return rules


def parse_inline_style(style_attr: str) -> dict[str, str]:
    return parse_declarations(style_attr)


def selector_matches_node(selector: str, node: DOMNode) -> bool:
    sel = selector.strip()
    if sel in {":root", "*", "html"}:
        return sel == node.tag
    # Simple single selector support: tag, .class, #id, tag.class
    if " " in sel or ">" in sel or ":" in sel:
        return False
    m = re.match(r"^([a-zA-Z0-9_-]+)?(?:\.([a-zA-Z0-9_-]+))?(?:#([a-zA-Z0-9_-]+))?$", sel)
    if not m:
        return False
    tag_part, cls_part, id_part = m.group(1), m.group(2), m.group(3)
    if tag_part and tag_part.lower() != node.tag:
        return False
    if cls_part and cls_part not in node.classes:
        return False
    if id_part and id_part != node.elem_id:
        return False
    return any((tag_part, cls_part, id_part))


def resolve_node_styles(node: DOMNode, rules: list[tuple[str, dict[str, str], int]]) -> dict[str, str]:
    merged: dict[str, str] = {}
    for sel, decls, _ in rules:
        if selector_matches_node(sel, node):
            merged.update(decls)
    if "style" in node.attrs:
        merged.update(parse_inline_style(node.attrs["style"]))
    return merged


def iter_nodes(node: DOMNode) -> Iterable[DOMNode]:
    yield node
    for child in node.children:
        yield from iter_nodes(child)


def extract_css_sources(content: str, suffix: str) -> list[tuple[str, int]]:
    if suffix == ".css":
        return [(content, 0)]
    blocks: list[tuple[str, int]] = []
    for m in STYLE_BLOCK_RE.finditer(content):
        line_offset = content[: m.start(1)].count("\n")
        blocks.append((m.group(1), line_offset))
    return blocks


def check_css_gradients(
    rules: list[tuple[str, dict[str, str], int]],
    findings: list[Finding],
) -> bool:
    found = False
    for sel, decls, line_no in rules:
        for prop, val in decls.items():
            if prop not in {"background", "background-image"}:
                continue
            for gm in GRADIENT_RE.finditer(val):
                grad_body = gm.group(1)
                hexes = {normalize_hex(h) for h in HEX_COLOR_RE.findall(grad_body)}
                has_purple = bool(hexes & INDIGO_PURPLE_HEX)
                has_pink = bool(hexes & PINK_MAGENTA_HEX)
                if has_purple and has_pink:
                    found = True
                    findings.append(
                        Finding(
                            rule="style.neon-gradient",
                            severity="ERROR",
                            message="检测到典型的蓝紫/粉紫霓虹渐变，建议替换为克制的单色阶材质或宿主变量。",
                            evidence=f"{sel} -> {prop}: {val}",
                            line=line_no,
                        )
                    )
    return found


def check_purple_dashed_borders(
    rules: list[tuple[str, dict[str, str], int]],
    warnings: list[Finding],
) -> None:
    for sel, decls, line_no in rules:
        for prop, val in decls.items():
            if not prop.startswith("border"):
                continue
            lower = val.lower()
            if "dashed" in lower:
                hexes = {normalize_hex(h) for h in HEX_COLOR_RE.findall(lower)}
                if hexes & (INDIGO_PURPLE_HEX | PINK_MAGENTA_HEX):
                    warnings.append(
                        Finding(
                            rule="style.neon-dashed-border",
                            severity="WARN",
                            message="检测到紫粉霓虹虚线框，易产生 AI 模板感；建议使用 1px 柔和 hairline。",
                            evidence=f"{sel} -> {prop}: {val}",
                            line=line_no,
                        )
                    )


def check_bare_font_stack(
    rules: list[tuple[str, dict[str, str], int]],
    mode: str,
    findings: list[Finding],
) -> str:
    if mode == "brownfield":
        return "SKIPPED_BROWNFIELD"
    body_fonts: list[str] = []
    has_custom_font_var = False
    for sel, decls, line_no in rules:
        if sel in {":root", "html", "body"}:
            for k in decls:
                if k.startswith("--font-"):
                    has_custom_font_var = True
        if sel in {"body", "html"} and "font-family" in decls:
            raw = decls["font-family"]
            if "var(" in raw:
                has_custom_font_var = True
                continue
            body_fonts.append((raw, line_no))

    has_heading_or_mono_font = any(
        sel in {"h1", "h2", ".display", ".mono", ".metric-num", ".price"} and "font-family" in decls
        for sel, decls, _ in rules
    )

    if has_custom_font_var or has_heading_or_mono_font:
        return "PASS"

    for raw, line_no in body_fonts:
        parts = [p.strip().strip('"').strip("'").lower() for p in raw.split(",") if p.strip()]
        if parts and all(p in DEFAULT_FONTS for p in parts):
            findings.append(
                Finding(
                    rule="type.bare-font-stack",
                    severity="ERROR",
                    message="greenfield 模式下正文仅使用默认字体栈且缺乏 Display/Mono 分层。",
                    evidence=f"body -> font-family: {raw}",
                    line=line_no,
                )
            )
            return "FAIL"
    return "PASS"


def check_heading_body_ratio(
    rules: list[tuple[str, dict[str, str], int]],
    findings: list[Finding],
) -> dict[str, object]:
    body_px: float | None = None
    p_px: float | None = None
    h1_px: float | None = None
    h1_line: int | None = None

    for sel, decls, line_no in rules:
        if "font-size" not in decls:
            continue
        if sel == "body":
            v = parse_length_px(decls["font-size"], base_px=16.0)
            if v is not None:
                body_px = v
    base_px = body_px if body_px is not None else 16.0

    for sel, decls, line_no in rules:
        if "font-size" not in decls:
            continue
        v = parse_length_px(decls["font-size"], base_px=base_px)
        if v is None:
            continue
        if sel == "p":
            p_px = v
        elif sel == "h1":
            h1_px = v
            h1_line = line_no

    ref_body = p_px if p_px is not None else body_px
    if h1_px is None or ref_body is None or ref_body <= 0:
        return {"status": "SKIPPED_NO_SIZES", "h1_px": h1_px, "body_px": ref_body}

    ratio = round(h1_px / ref_body, 2)
    if ratio < RATIO_THRESHOLD:
        findings.append(
            Finding(
                rule="type.heading-body-ratio",
                severity="ERROR",
                message=f"主标题与正文字阶比 {ratio:.2f}x 低于 {RATIO_THRESHOLD:.1f}x 要求。",
                evidence=f"h1={h1_px:g}px, body/p={ref_body:g}px, ratio={ratio:.2f}x",
                line=h1_line,
            )
        )
        return {"status": "FAIL", "h1_px": h1_px, "body_px": ref_body, "ratio": ratio}
    return {"status": "PASS", "h1_px": h1_px, "body_px": ref_body, "ratio": ratio}


def check_css_tabular_nums_only(
    rules: list[tuple[str, dict[str, str], int]],
    findings: list[Finding],
) -> str:
    global_tabular = any(
        sel in {"html", "body", ":root"}
        and "tabular-nums" in decls.get("font-variant-numeric", "").lower()
        for sel, decls, _ in rules
    )
    if global_tabular:
        return "PASS"
    failed = False
    for sel, decls, line_no in rules:
        tokens = set(re.findall(r"[a-zA-Z]+", sel.lower()))
        if tokens & METRIC_CLASS_HINTS:
            fvn = decls.get("font-variant-numeric", "").lower()
            if "tabular-nums" not in fvn:
                failed = True
                findings.append(
                    Finding(
                        rule="type.tabular-nums",
                        severity="ERROR",
                        message="数字/价格指标选择器缺少 font-variant-numeric: tabular-nums。",
                        evidence=f"{sel} (font-variant-numeric={fvn or 'unset'})",
                        line=line_no,
                    )
                )
    return "FAIL" if failed else "PASS"


def has_source_citation(node: DOMNode) -> bool:
    current: DOMNode | None = node
    for _ in range(3):
        if current is None:
            break
        if current.attrs.get("data-source") or current.attrs.get("cite"):
            return True
        if current.tag == "cite":
            return True
        txt = current.full_text()
        if any(hint in txt for hint in SOURCE_HINTS):
            return True
        current = current.parent
    return False


def check_html_nodes(
    root: DOMNode,
    rules: list[tuple[str, dict[str, str], int]],
    findings: list[Finding],
) -> dict[str, str]:
    statuses = {
        "emoji_icon": "PASS",
        "unattributed_metric": "PASS",
        "tabular_nums": "PASS",
        "concentric_radius": "PASS",
    }

    global_tabular = any(
        sel in {"html", "body", ":root"}
        and "tabular-nums" in decls.get("font-variant-numeric", "").lower()
        for sel, decls, _ in rules
    )

    body_px = 16.0
    for sel, decls, _ in rules:
        if sel == "body" and "font-size" in decls:
            v = parse_length_px(decls["font-size"], base_px=16.0)
            if v is not None:
                body_px = v

    checked_tabular_nodes: set[int] = set()

    for node in iter_nodes(root):
        if node.tag in {"style", "script", "head", "title", "meta", "link"}:
            continue

        # 1. Emoji & unattributed fake metric check on direct text nodes
        for line_no, text in node.texts:
            emojis = EMOJI_RE.findall(text)
            if emojis:
                statuses["emoji_icon"] = "FAIL"
                uniq = "".join(dict.fromkeys(emojis))
                findings.append(
                    Finding(
                        rule="ui.emoji-icon",
                        severity="ERROR",
                        message="检测到界面文本中使用 Emoji 冒充 UI 图标，请替换为 1.5px 几何 SVG 或编号。",
                        evidence=f"<{node.tag}> 含 Emoji [{uniq}]：{text}",
                        line=line_no,
                    )
                )
            for mm in UNATTRIBUTED_METRIC_RE.finditer(text):
                if not has_source_citation(node):
                    statuses["unattributed_metric"] = "FAIL"
                    findings.append(
                        Finding(
                            rule="content.unattributed-metric",
                            severity="ERROR",
                            message="检测到无出处营销假数字口号，请删除或补充 data-source 来源标注。",
                            evidence=f"<{node.tag}> 匹配 '{mm.group(0)}'：{text}",
                            line=line_no,
                        )
                    )

        # 2. Numeric metric tabular-nums check
        if id(node) not in checked_tabular_nodes and node.tag not in {"document", "html", "body"}:
            class_tokens = {
                tok
                for cls in node.classes
                for tok in re.findall(r"[a-zA-Z]+", cls.lower())
            }
            id_tokens = set(re.findall(r"[a-zA-Z]+", node.elem_id.lower()))
            direct_text = " ".join(t for _, t in node.texts)
            is_metric_node = bool((class_tokens | id_tokens) & METRIC_CLASS_HINTS) or bool(
                CURRENCY_OR_LARGE_NUM_RE.search(direct_text)
            )
            if is_metric_node and not global_tabular:
                resolved = resolve_node_styles(node, rules)
                fvn = resolved.get("font-variant-numeric", "").lower()
                if "tabular-nums" not in fvn:
                    statuses["tabular_nums"] = "FAIL"
                    checked_tabular_nodes.add(id(node))
                    findings.append(
                        Finding(
                            rule="type.tabular-nums",
                            severity="ERROR",
                            message="数字/价格指标缺少 font-variant-numeric: tabular-nums。",
                            evidence=f"<{node.tag} class='{node.attrs.get('class', '')}'> text='{direct_text}'",
                            line=node.line,
                        )
                    )

        # 3. Nested concentric border-radius check
        if node.parent is not None and node.tag not in {"document", "html", "body"}:
            parent_style = resolve_node_styles(node.parent, rules)
            child_style = resolve_node_styles(node, rules)
            r_out = parse_border_radius_px(parent_style.get("border-radius", ""), base_px=body_px)
            r_in = parse_border_radius_px(child_style.get("border-radius", ""), base_px=body_px)
            pad = parse_padding_min_px(parent_style.get("padding", ""), base_px=body_px)
            if r_out is not None and r_in is not None and pad is not None:
                expected_r_out = r_in + pad
                diff = abs(r_out - expected_r_out)
                if diff > RADIUS_TOLERANCE_PX:
                    statuses["concentric_radius"] = "FAIL"
                    findings.append(
                        Finding(
                            rule="geom.concentric-radius",
                            severity="ERROR",
                            message=(
                                f"嵌套圆角不满足同心公式 R_outer = R_inner + Padding"
                                f"（误差 {diff:.1f}px > {RADIUS_TOLERANCE_PX:.1f}px）。"
                            ),
                            evidence=(
                                f"outer <{node.parent.tag} class='{node.parent.attrs.get('class', '')}'> "
                                f"R={r_out:g}px, P={pad:g}px; "
                                f"inner <{node.tag} class='{node.attrs.get('class', '')}'> "
                                f"R={r_in:g}px; expected R_outer={expected_r_out:g}px"
                            ),
                            line=node.line,
                        )
                    )

    return statuses


def detect_host_tokens(rules: list[tuple[str, dict[str, str], int]]) -> list[str]:
    tokens: list[str] = []
    for _, decls, _ in rules:
        for prop in decls:
            if prop.startswith("--host-") and prop not in tokens:
                tokens.append(prop)
    return tokens


def audit_file(target_path: Path, mode: str) -> dict[str, object]:
    content = target_path.read_text(encoding="utf-8")
    suffix = target_path.suffix.lower()

    css_blocks = extract_css_sources(content, suffix)
    rules: list[tuple[str, dict[str, str], int]] = []
    for css_text, offset in css_blocks:
        rules.extend(parse_css_rules(css_text, line_offset=offset))

    findings: list[Finding] = []
    warnings: list[Finding] = []

    neon_found = check_css_gradients(rules, findings)
    check_purple_dashed_borders(rules, warnings)
    bare_font_status = check_bare_font_stack(rules, mode, findings)
    ratio_info = check_heading_body_ratio(rules, findings)
    host_tokens = detect_host_tokens(rules)

    checks: dict[str, object] = {
        "neon_gradient": "FAIL" if neon_found else "PASS",
        "bare_font_stack": bare_font_status,
        "heading_body_ratio": ratio_info,
    }

    if suffix in {".html", ".htm"}:
        builder = TreeBuilder()
        builder.feed(content)
        builder.close()
        html_checks = check_html_nodes(builder.root, rules, findings)
        checks.update(html_checks)
    else:
        tab_status = check_css_tabular_nums_only(rules, findings)
        checks.update(
            {
                "emoji_icon": "SKIPPED_CSS_ONLY",
                "unattributed_metric": "SKIPPED_CSS_ONLY",
                "tabular_nums": tab_status,
                "concentric_radius": "SKIPPED_CSS_ONLY",
            }
        )

    if mode == "brownfield":
        checks["host_tokens_preserved"] = host_tokens

    exit_code = 1 if findings else 0
    return {
        "path": str(target_path),
        "mode": mode,
        "status": "FAIL" if exit_code == 1 else "PASS",
        "exit_code": exit_code,
        "summary": {
            "errors": len(findings),
            "warnings": len(warnings),
        },
        "checks": checks,
        "violations": [asdict(f) for f in findings],
        "warnings": [asdict(w) for w in warnings],
    }


def render_text_report(report: dict[str, object]) -> str:
    summary = report["summary"]
    lines = [
        f"ui-craft audit: {report['status']} (mode={report['mode']}, errors={summary['errors']}, warnings={summary['warnings']})",
        f"file: {report['path']}",
    ]
    for item in report["violations"]:
        loc = f"line {item['line']}" if item["line"] is not None else "line ?"
        lines.append(f"  [ERROR] {item['rule']} ({loc}): {item['message']}")
        lines.append(f"          evidence: {item['evidence']}")
    for item in report["warnings"]:
        loc = f"line {item['line']}" if item["line"] is not None else "line ?"
        lines.append(f"  [WARN]  {item['rule']} ({loc}): {item['message']}")
        lines.append(f"          evidence: {item['evidence']}")
    host_tokens = report["checks"].get("host_tokens_preserved")
    if isinstance(host_tokens, list) and host_tokens:
        lines.append(f"  [INFO]  preserved host tokens ({len(host_tokens)}): {', '.join(host_tokens)}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="audit_ui_craft.py",
        description="Read-only deterministic HTML/CSS auditor for xiliab/ui-craft.",
    )
    parser.add_argument("target", help="Path to an HTML (.html/.htm) or CSS (.css) file to audit.")
    parser.add_argument(
        "--mode",
        choices=("greenfield", "brownfield"),
        default="greenfield",
        help="Audit mode: greenfield (standalone page) or brownfield (existing host design system).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit structured JSON report to stdout.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2

    target = Path(args.target)
    if not target.exists() or not target.is_file():
        print(f"Input error: file not found: {target}", file=sys.stderr)
        return 2
    if target.suffix.lower() not in SUPPORTED_SUFFIXES:
        print(
            f"Input error: unsupported file extension '{target.suffix}' (expected one of {sorted(SUPPORTED_SUFFIXES)})",
            file=sys.stderr,
        )
        return 2

    try:
        report = audit_file(target, args.mode)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"Input error: failed to read {target}: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_text_report(report))
    return int(report["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
