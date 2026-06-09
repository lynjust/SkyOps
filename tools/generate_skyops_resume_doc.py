from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


OUT = Path("SkyOps_Agent_Resume.docx")


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, v in [("top", top), ("start", start), ("bottom", bottom), ("end", end)]:
        node = tc_mar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(v))
        node.set(qn("w:type"), "dxa")


def set_table_width(table, widths: list[int]) -> None:
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(sum(widths)))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_grid = tbl.tblGrid
    for child in list(tbl_grid):
        tbl_grid.remove(child)
    for width in widths:
        grid_col = OxmlElement("w:gridCol")
        grid_col.set(qn("w:w"), str(width))
        tbl_grid.append(grid_col)
    for row in table.rows:
        for idx, cell in enumerate(row.cells):
            cell.width = Inches(widths[idx] / 1440)
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.tcW
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(widths[idx]))
            tc_w.set(qn("w:type"), "dxa")
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            set_cell_margins(cell)


def set_table_indent(table, indent: int = 120) -> None:
    tbl_pr = table._tbl.tblPr
    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), str(indent))
    tbl_ind.set(qn("w:type"), "dxa")


def set_run(run, *, size=10.5, bold=False, color="000000") -> None:
    run.font.name = "Calibri"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)


def add_heading(doc: Document, text: str, level: int = 1) -> None:
    p = doc.add_paragraph()
    style = f"Heading {level}"
    p.style = style
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    set_run(run, size=16 if level == 1 else 13 if level == 2 else 12, bold=True, color="2E74B5" if level < 3 else "1F4D78")


def add_bullet(doc: Document, text: str, *, bold_prefix: str | None = None) -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(4)
    if bold_prefix and text.startswith(bold_prefix):
        r1 = p.add_run(bold_prefix)
        set_run(r1, size=10.5, bold=True)
        r2 = p.add_run(text[len(bold_prefix) :])
        set_run(r2, size=10.5)
    else:
        run = p.add_run(text)
        set_run(run, size=10.5)


def add_key_value_table(doc: Document) -> None:
    table = doc.add_table(rows=4, cols=2)
    table.style = "Table Grid"
    set_table_width(table, [1800, 7560])
    set_table_indent(table)
    rows = [
        ("项目定位", "无人机运维场景下的多 Agent 任务执行与安全编排平台，覆盖低空巡检、任务规划、飞行监控、异常处置和报告生成。"),
        ("核心链路", "NLU -> Rewrite -> Arbitration -> Router -> TaskGraph -> Sub-Agent -> MCP Tool -> Approval -> Eval -> NLG。"),
        ("技术栈", "Python / FastAPI / LangGraph / DeepSeek-V3.2 / Prompt Engineering / Redis Memory / MCP / Function Calling / React。"),
        ("面试口径", "从地面端 NLU 与 MCP 服务联动升级为端到端 Agent 系统，重点解决复杂任务编排、安全审批、可观测和评测闭环。"),
    ]
    for idx, (key, value) in enumerate(rows):
        c0, c1 = table.rows[idx].cells
        set_cell_shading(c0, "E8EEF5")
        for p in c0.paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r0 = c0.paragraphs[0].add_run(key)
        set_run(r0, size=10, bold=True, color="1F3A5F")
        r1 = c1.paragraphs[0].add_run(value)
        set_run(r1, size=10)


def configure_styles(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(0.7)
    section.bottom_margin = Inches(0.7)
    section.left_margin = Inches(0.75)
    section.right_margin = Inches(0.75)
    section.header_distance = Inches(0.35)
    section.footer_distance = Inches(0.35)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(4)
    normal.paragraph_format.line_spacing = 1.15

    for name, size, color, before, after in [
        ("Heading 1", 16, "2E74B5", 10, 4),
        ("Heading 2", 13, "2E74B5", 8, 3),
        ("Heading 3", 12, "1F4D78", 6, 2),
    ]:
        style = styles[name]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True

    bullet = styles["List Bullet"]
    bullet.font.name = "Calibri"
    bullet._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    bullet.font.size = Pt(10.5)
    bullet.paragraph_format.left_indent = Inches(0.25)
    bullet.paragraph_format.first_line_indent = Inches(-0.12)
    bullet.paragraph_format.space_after = Pt(4)
    bullet.paragraph_format.line_spacing = 1.15


def build_doc() -> None:
    doc = Document()
    configure_styles(doc)

    title = doc.add_paragraph()
    title.paragraph_format.space_after = Pt(1)
    r = title.add_run("个人简历 - Agent 工程项目经历")
    set_run(r, size=20, bold=True, color="0B2545")

    meta = doc.add_paragraph()
    meta.paragraph_format.space_after = Pt(6)
    r = meta.add_run("姓名：__________    电话：__________    邮箱：__________    目标岗位：AI Agent / LLM 应用工程师")
    set_run(r, size=10, color="555555")

    add_heading(doc, "SkyOps Agent｜多 Agent 无人机运维与安全编排平台", 1)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(5)
    r = p.add_run("2025.04-至今    端到端 Agent 系统 / NLU 与 MCP 服务联动升级项目")
    set_run(r, size=10.5, bold=True, color="1F3A5F")

    add_key_value_table(doc)

    add_heading(doc, "核心职责与实现", 2)
    bullets = [
        "多 Agent 协同架构：主 Agent 负责任务改写、智能仲裁、路由决策和 TaskGraph 编排；子 Agent 负责航线规划、飞前检查、飞行监控、异常处置、数据分析、报告生成等专业任务。",
        "智能仲裁与对话分发：基于 DeepSeek-V3.2 + Prompt Engineering 构建仲裁链路，将输入分发为操作指导、指令下发、功能查询、无意义等类型，并结合 Redis/Memory 管理多轮上下文。",
        "双层意图识别：采用轻量模型 Top-K 召回 + LLM 精排与槽位抽取，减少 200+ 技能场景下全量 Function Calling 成本，提升高频请求响应效率。",
        "动态 Function Calling 优化：通过意图召回、工具 manifest、canonical tool mapping 控制每轮暴露给大模型的工具集合，降低 token 消耗和工具误选率。",
        "Query Rewrite 优化：结合短期记忆、工作记忆和长期摘要，对“刚才那个任务”“它现在电量多少”等指代输入进行上下文补全，提升多轮任务型对话稳定性。",
        "LangGraph 人工审批：基于 StateGraph 显式表达 classify_action -> run_guard -> human_approval -> finalize；通过 interrupt + checkpoint 暂停安全关键动作，通过 Command(resume=...) 恢复审批后的工作流。",
        "MCPGateway 工具门控：统一管理 MCP 工具调用、权限等级、审批创建和审计日志；L0-L2 工具可自动执行，L3/L4 工具必须审批，L5 禁止工具直接 blocked 并写审计。",
        "Agent Card 与 Tool Manifest：为每个子 Agent 定义输入输出 schema、能力边界、可用工具和最大权限，避免 Agent 越权调用工具。",
        "全链路 Eval/Harness：覆盖 Router 准确率、NLU intent/slot 准确率、Tool Chain 通过率、Evaluator Gate、Plan-first 质量、安全拒识率等指标；失败样本沉淀为回归集。",
        "可观测性建设：输出脱敏 Trace，记录 route decision、TaskGraph、tool trace、approval 状态、evaluation gate 和耗时信息，支持线上问题归因和稳定性优化。",
    ]
    for item in bullets:
        add_bullet(doc, item)

    add_heading(doc, "与原 NLU/MCP 项目的升级关系", 2)
    for item in [
        "原项目侧重地面端 NLU、无效语义拒识、双层意图识别、Query 改写和 MCP 服务联动；SkyOps 将这些能力升级为可编排、可审批、可审计、可评测的 Agent 工程体系。",
        "原有指标可作为基础能力背书：无效语义拒识率 90%+，BERT-Large Top-5 意图召回率 98%，整体意图准确率 88%，槽位准确率 91%，支撑 200+ 技能接入。",
        "优化重点从“识别准确”扩展到“任务闭环稳定”：引入 Router、TaskGraph、Sub-Agent、MCPGateway、LangGraph Human-in-the-loop、Eval 与 Trace，解决复杂任务自动执行中的安全和稳定性问题。",
    ]:
        add_bullet(doc, item)

    add_heading(doc, "面试 30 秒介绍", 2)
    p = doc.add_paragraph()
    text = (
        "我之前做的是地面端 NLU 和 MCP 服务联动，后来把它升级成 SkyOps 这种多 Agent 工程化系统。"
        "核心链路是主 Agent 做 rewrite、仲裁、路由和 TaskGraph 编排，子 Agent 做具体任务执行，所有工具调用统一经过 MCPGateway 做权限、审批和审计。"
        "安全关键动作通过 LangGraph interrupt 暂停，人工 approve/reject 后再用 thread_id 恢复原工作流。"
        "评估上不只看最终回复，而是拆成 Router、NLU、Tool Chain、Evaluator、Safety 多层 Eval，失败样本进入回归集持续优化。"
    )
    r = p.add_run(text)
    set_run(r, size=10.5)

    add_heading(doc, "高频追问准备", 2)
    qa = [
        ("为什么不用一个大 Agent 调所有工具？", "工具过多会占用上下文并降低选择准确率；拆分 Router、TaskGraph、Sub-Agent、MCPGateway 和 Evaluator 后，每一步可单测、可审计、可回归。"),
        ("MCPGateway 是什么？", "它是所有后端工具调用的统一执行网关，负责权限判断、审批生成、工具执行和审计记录，Agent 不能绕过它调用有副作用能力。"),
        ("LangGraph 有什么用？", "它负责安全关键动作状态机，用 interrupt + checkpoint 实现人工审批中断，用 Command(resume=...) 恢复同一个 graph thread。"),
        ("Memory 怎么设计？", "短期记忆保存最近对话，工作记忆保存 active route、intent、slots 和 pending action，长期记忆保存摘要和稳定 facts；Memory 只提供上下文，不提供权限。"),
    ]
    table = doc.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    set_table_width(table, [2880, 6480])
    set_table_indent(table)
    table.rows[0].cells[0].text = "问题"
    table.rows[0].cells[1].text = "回答要点"
    for cell in table.rows[0].cells:
        set_cell_shading(cell, "E8EEF5")
        for p in cell.paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in p.runs:
                set_run(run, size=10, bold=True, color="1F3A5F")
    for q, a in qa:
        cells = table.add_row().cells
        cells[0].text = ""
        cells[1].text = ""
        rq = cells[0].paragraphs[0].add_run(q)
        set_run(rq, size=9.5, bold=True)
        ra = cells[1].paragraphs[0].add_run(a)
        set_run(ra, size=9.5)
        for cell in cells:
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER

    footer = doc.sections[0].footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rf = footer.add_run("SkyOps Agent 项目经历 | 面试版")
    set_run(rf, size=9, color="777777")

    doc.save(OUT)


if __name__ == "__main__":
    build_doc()
    print(OUT.resolve())
