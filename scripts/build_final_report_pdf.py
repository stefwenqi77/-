from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROFILE = PROJECT_ROOT / "reports" / "report_profile.json"
DEFAULT_SOURCE = PROJECT_ROOT / "reports" / "FinalProject报告草稿.md"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="生成Final Project PDF报告")
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--final", action="store_true", help="实名信息完整时生成最终命名PDF")
    return parser.parse_args()


def load_content(profile_path: Path, source_path: Path) -> tuple[dict, str]:
    profile = json.loads(profile_path.read_text(encoding="utf-8-sig"))
    content = source_path.read_text(encoding="utf-8")
    for key, value in profile.items():
        content = content.replace("{{" + key + "}}", str(value))
    return profile, content


def profile_is_complete(profile: dict) -> bool:
    required = ("submitter_name", "submitter_id", "team_members", "team_division", "personal_reflection")
    return all(
        profile.get(key)
        and "请填写" not in str(profile[key])
        and "请本人" not in str(profile[key])
        for key in required
    )


def build_pdf(markdown: str, output_path: Path, draft: bool) -> None:
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import (
            PageBreak,
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
        )
    except ImportError as exc:
        raise RuntimeError("生成PDF需要安装 reportlab>=4.2") from exc

    font_path = Path(r"C:\Windows\Fonts\simhei.ttf")
    if not font_path.exists():
        raise RuntimeError(f"缺少中文字体: {font_path}")
    pdfmetrics.registerFont(TTFont("SimHei", str(font_path)))
    styles = getSampleStyleSheet()
    base = ParagraphStyle(
        "ChineseBody",
        parent=styles["BodyText"],
        fontName="SimHei",
        fontSize=10.5,
        leading=17,
        spaceAfter=5,
        textColor=colors.HexColor("#1f2937"),
    )
    heading_styles = {
        1: ParagraphStyle("H1CN", parent=base, fontSize=22, leading=30, alignment=TA_CENTER, spaceAfter=16),
        2: ParagraphStyle("H2CN", parent=base, fontSize=15, leading=22, spaceBefore=12, spaceAfter=8, textColor=colors.HexColor("#123b70")),
        3: ParagraphStyle("H3CN", parent=base, fontSize=12, leading=18, spaceBefore=8, spaceAfter=5, textColor=colors.HexColor("#1d4ed8")),
    }
    code_style = ParagraphStyle(
        "CodeCN", parent=base, fontSize=8.5, leading=13, leftIndent=8, rightIndent=8,
        backColor=colors.HexColor("#f3f6fa"), borderPadding=6,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(
        str(output_path), pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title="NL2SQL Final Project 报告",
    )
    story = []
    lines = markdown.splitlines()
    index = 0
    in_code = False
    code_lines = []
    while index < len(lines):
        line = lines[index]
        if line.startswith("```"):
            if in_code:
                escaped = "<br/>".join(_escape(value) for value in code_lines)
                story.extend([Paragraph(escaped, code_style), Spacer(1, 5)])
                code_lines = []
                in_code = False
            else:
                in_code = True
            index += 1
            continue
        if in_code:
            code_lines.append(line)
            index += 1
            continue
        if line.startswith("|") and index + 1 < len(lines) and lines[index + 1].startswith("| ---"):
            table_lines = [line]
            index += 2
            while index < len(lines) and lines[index].startswith("|"):
                table_lines.append(lines[index])
                index += 1
            data = [[Paragraph(_escape(cell.strip()), base) for cell in row.strip("|").split("|")] for row in table_lines]
            table = Table(data, repeatRows=1, hAlign="LEFT")
            table.setStyle(TableStyle([
                ("FONTNAME", (0, 0), (-1, -1), "SimHei"),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaf2fb")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b9c7d8")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]))
            story.extend([table, Spacer(1, 8)])
            continue
        heading = re.match(r"^(#{1,3})\s+(.*)$", line)
        if heading:
            level = len(heading.group(1))
            if level == 1 and story:
                story.append(PageBreak())
            story.append(Paragraph(_escape(heading.group(2)), heading_styles[level]))
        elif line.strip():
            bullet = re.match(r"^(?:[-*]|\d+\.)\s+(.*)$", line)
            if bullet:
                story.append(Paragraph("· " + _inline_markup(bullet.group(1)), base))
            else:
                story.append(Paragraph(_inline_markup(line), base))
        else:
            story.append(Spacer(1, 4))
        index += 1

    def add_page(canvas, doc):
        canvas.saveState()
        canvas.setFont("SimHei", 8)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawCentredString(A4[0] / 2, 10 * mm, f"第 {doc.page} 页")
        if draft:
            canvas.setFillColor(colors.Color(0.8, 0.1, 0.1, alpha=0.18))
            canvas.setFont("SimHei", 32)
            canvas.translate(A4[0] / 2, A4[1] / 2)
            canvas.rotate(35)
            canvas.drawCentredString(0, 0, "草稿：需填写真实个人信息")
        canvas.restoreState()

    document.build(story, onFirstPage=add_page, onLaterPages=add_page)


def _escape(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _inline_markup(value: str) -> str:
    escaped = _escape(value)
    escaped = re.sub(r"`([^`]+)`", r"<font name='SimHei' color='#334155'>\1</font>", escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", escaped)
    return escaped


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args()
    profile, content = load_content(args.profile, args.source)
    complete = profile_is_complete(profile)
    if args.final and not complete:
        raise SystemExit("团队信息或个人感想仍是占位内容，拒绝生成最终版PDF。")
    if args.output:
        output = args.output
    elif args.final:
        output = PROJECT_ROOT / "output" / "pdf" / f"{profile['submitter_id']}+{profile['submitter_name']}+FinalProject报告.pdf"
    else:
        output = PROJECT_ROOT / "output" / "pdf" / "NL2SQL_FinalProject报告_待填写.pdf"
    build_pdf(content, output, draft=not complete)
    print(f"PDF created: {output}")
    print(f"Profile complete: {complete}")


if __name__ == "__main__":
    main()
