from gzip import decompress
from html import escape
from io import BytesIO
from pathlib import Path
from threading import Lock
from urllib.parse import quote

from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import CondPageBreak, KeepTogether, LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from app.domain.annotation import Evidence
from app.domain.localization import Compartment
from app.domain.report import PaeSummary, ReportSnapshot

MARGIN = 46
WIDTH = A4[0] - MARGIN * 2 - 12
FONT = "ProtInsightReportSans"
FONT_FILE = Path(__file__).resolve().parents[1] / "fonts" / "NotoSansSC-Regular.ttf.gz"
PDF_LOCK = Lock()
INK = colors.HexColor("#13283a")
MUTED = colors.HexColor("#506677")
TEAL = colors.HexColor("#087e78")
BLUE = colors.HexColor("#335f9e")
PALE = colors.HexColor("#e8f1f4")
RULE = colors.HexColor("#cbdce4")
BODY = ParagraphStyle("ReportBody", fontName=FONT, fontSize=9.5, leading=15, textColor=INK, spaceAfter=5)
CAPTION = ParagraphStyle("ReportCaption", parent=BODY, fontSize=8.6, leading=13.2, textColor=MUTED, spaceAfter=6)
CELL = ParagraphStyle("ReportCell", parent=BODY, fontSize=8.8, leading=13, spaceAfter=0)
HEADER = ParagraphStyle("ReportTableHeader", parent=CELL, textColor=INK)
TITLE = ParagraphStyle("ReportTitle", parent=BODY, fontSize=26, leading=38, spaceAfter=3, keepWithNext=True)
SECTION = ParagraphStyle("ReportSection", parent=BODY, fontSize=15, leading=23, textColor=TEAL,
                         spaceBefore=13, spaceAfter=5)
SUBSECTION = ParagraphStyle("ReportSubsection", parent=BODY, fontSize=11, leading=17,
                            spaceBefore=7)
STRUCTURE_SOURCES = {"alphafold_db": "AlphaFold DB 预计算结构", "esmfold": "ESMFold v1 实时预测", "upload": "任务上传坐标"}
SECONDARY_NAMES = {"H": "H  螺旋", "E": "E  折叠", "C": "C  卷曲"}
LOCATION_NAMES: dict[Compartment, str] = {
    "nucleus": "细胞核", "cytoplasm": "细胞质", "cell_membrane": "细胞膜", "mitochondrion": "线粒体",
    "extracellular": "细胞外", "endoplasmic_reticulum": "内质网", "plastid": "质体（含叶绿体）",
    "golgi": "高尔基体", "lysosome_vacuole": "溶酶体 / 液泡", "peroxisome": "过氧化物酶体",
}
GO_NAMES = {"F": "分子功能", "P": "生物过程", "C": "细胞组分"}


def paragraph(text: object, style: ParagraphStyle = BODY) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def source_link(text: str, url: str) -> Paragraph:
    return Paragraph(f'<link href="{escape(url, quote=True)}" color="#086d72">{escape(text)}</link>', CAPTION)


def table(headers: list[str], rows: list[list[str]], fractions: list[float]) -> LongTable:
    result = LongTable(
        [[paragraph(title, HEADER) for title in headers], *[[paragraph(cell, CELL) for cell in row] for row in rows]],
        colWidths=[WIDTH * part for part in fractions], hAlign="LEFT", repeatRows=1, splitInRow=1,
    )
    result.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), PALE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, 0), (-1, 0), 0.65, RULE), ("LINEBELOW", (0, 1), (-1, -1), 0.3, PALE),
    ]))
    return result


def column_chart(values: list[tuple[str, int]]) -> Drawing:
    chart = Drawing(WIDTH, 102)
    left, height, baseline = 29, 58, 21
    step = (WIDTH - left - 4) / len(values)
    cap = max(max(value for _, value in values), 1)
    for fraction, tick in [(0, "0"), (1, str(cap))]:
        y = baseline + fraction * height
        chart.add(Line(left, y, WIDTH - 4, y, strokeColor=RULE, strokeWidth=0.5))
        chart.add(String(left - 7, y - 2, tick, fontName=FONT, fontSize=8, textAnchor="end", fillColor=MUTED))
    for index, (label, value) in enumerate(values):
        x = left + step * index + step / 2
        if value:
            chart.add(Rect(x - step * 0.26, baseline, step * 0.52, height * value / cap,
                           strokeColor=None, fillColor=TEAL))
        chart.add(String(x, 7, label, fontName=FONT, fontSize=8.7, textAnchor="middle", fillColor=INK))
    chart.add(String(0, 94, "氨基酸组成 · 残基数", fontName=FONT, fontSize=8.4, fillColor=MUTED))
    return chart


def horizontal_chart(values: list[tuple[str, float, str, bool]]) -> Drawing:
    step, left, right = 17, 105, WIDTH - 84
    chart = Drawing(WIDTH, len(values) * step + 4)
    for index, (name, ratio, key, highlighted) in enumerate(values):
        y = (len(values) - index - 1) * step + 4
        chart.add(String(0, y + 1, name, fontName=FONT, fontSize=8.8, fillColor=INK))
        chart.add(Rect(left, y, right - left, 7, fillColor=PALE, strokeColor=None))
        if ratio > 0:
            chart.add(Rect(left, y, (right - left) * ratio, 7, fillColor=TEAL if highlighted else BLUE, strokeColor=None))
        chart.add(String(WIDTH - 1, y + 1, key, fontName=FONT, fontSize=8.8, textAnchor="end", fillColor=MUTED))
    return chart


def pae_chart(pae: PaeSummary) -> Drawing:
    chart = Drawing(WIDTH, 143)
    left, bottom, side = 35, 22, 108
    scale = side / len(pae.interval_means)
    for row, values in enumerate(pae.interval_means):
        for column, value in enumerate(values):
            strength = min(1.0, value / pae.max_error)
            color = colors.linearlyInterpolatedColor(colors.HexColor("#36bc9e"), INK, 0, 1, strength)
            chart.add(Rect(left + column * scale, bottom + side - (row + 1) * scale,
                           scale + 0.04, scale + 0.04, fillColor=color, strokeColor=None))
    first, last = str(pae.sequence_start), str(pae.sequence_start + pae.length - 1)
    for x, y, text in [(left, 11, first), (left + side - 11, 11, last), (2, bottom + side - 8, first), (2, bottom, last)]:
        chart.add(String(x, y, text, fontName=FONT, fontSize=8, fillColor=MUTED))
    chart.add(String(161, 112, f"PAE  ·  {pae.length} × {pae.length} 残基", fontName=FONT, fontSize=10, fillColor=INK))
    chart.add(String(161, 93, "横轴：对齐残基     纵轴：误差残基", fontName=FONT, fontSize=8.7, fillColor=MUTED))
    chart.add(String(161, 77, "色值为原始矩阵区间均值，原始值可从 JSON 的 API 链接读取。",
                     fontName=FONT, fontSize=8.2, fillColor=MUTED))
    for index in range(24):
        shade = colors.linearlyInterpolatedColor(colors.HexColor("#36bc9e"), INK, 0, 1, index / 23)
        chart.add(Rect(161 + index * 4, 51, 4.04, 7, fillColor=shade, strokeColor=None))
    chart.add(String(161, 38, "0 Å", fontName=FONT, fontSize=8.2, fillColor=MUTED))
    chart.add(String(257, 38, f"{pae.max_error:g} Å", fontName=FONT, fontSize=8.2, textAnchor="end", fillColor=MUTED))
    return chart


def _evidence_label(items: list[Evidence]) -> str:
    return "；".join(" ".join(filter(None, [item.code, item.source, item.reference])) for item in items) or "未列出"


def _basic_info(report: ReportSnapshot) -> list:
    task = report.task
    name = task.name or task.fasta_id or task.accession or "蛋白质分析任务"
    return [
        paragraph("蛋白质综合分析报告", TITLE), paragraph(name, SUBSECTION),
        paragraph(f"任务 {task.id}   ·   生成时间 {report.generated_at:%Y-%m-%d %H:%M} UTC", CAPTION),
        paragraph("蛋白质基本信息", SECTION),
        table(["字段", "当前任务"], [
            ["序列长度", f"{len(task.sequence):,} aa"], ["FASTA 标识", task.fasta_id or "文本输入"],
            ["输入 accession", task.accession or "未填写"], ["输入物种", task.organism or "未填写"],
            ["序列 SHA-256", task.sequence_hash],
        ], [0.25, 0.75]),
    ]


def _sequence(report: ReportSnapshot) -> list:
    title = [CondPageBreak(83), paragraph("氨基酸组成与理化性质", SECTION)]
    result = report.sequence_analysis
    if result is None:
        return title + [paragraph("当前任务尚无已保存的序列分析。", CAPTION)]
    return title + [paragraph(f"Biopython {result.biopython_version} · ProtParam。分子量和等电点为基于序列的估算。", CAPTION),
            table(["性质", "结果"], [
                ["理论分子量", f"{result.molecular_weight_da:,.2f} Da"], ["理论等电点 (pI)", f"{result.isoelectric_point:.2f}"],
                ["疏水性指数 (GRAVY)", f"{result.gravy:.3f}"], ["不稳定指数", f"{result.instability_index:.2f}"],
                ["芳香族残基比例", f"{result.aromaticity_percentage:.2f}%"],
            ], [0.52, 0.48]), Spacer(1, 7), column_chart([(item.residue, item.count) for item in result.composition])]


def _functional(report: ReportSnapshot) -> list:
    items = [CondPageBreak(110), paragraph("功能结构域与 GO 注释", SECTION)]
    annotation = report.functional_annotation
    if annotation is None:
        return items + [paragraph("当前任务尚无已保存的功能注释。", CAPTION)]
    items.extend([
        paragraph(f"{annotation.protein_name} · {annotation.organism or '物种未列出'}"),
        source_link(f"UniProtKB {annotation.accession} · {annotation.uniprot_release or '发布版本未列出'}",
                    f"https://www.uniprot.org/uniprotkb/{quote(annotation.accession, safe='')}/entry"),
        paragraph(f"InterPro {annotation.interpro_release or '发布版本未列出'}。序列匹配状态：" + {
            "matched": "已核对", "not_found": "未检索到记录", "sequence_mismatch": "参考序列不同",
        }[annotation.interpro_status], CAPTION),
        CondPageBreak(86), paragraph(f"结构域与特征（{len(annotation.features)}）", SUBSECTION),
    ])
    if annotation.features:
        items.append(table(["名称 / 编号", "序列区间", "来源和证据"], [
            [f"{item.name} ({item.id})", ", ".join(f"{r.start}-{r.end}" if r.start != r.end else str(r.start) for r in item.ranges),
             f"{item.source} · {_evidence_label(item.evidence)}"] for item in annotation.features
        ], [0.42, 0.19, 0.39]))
    else:
        items.append(paragraph("已获取的数据库记录未列出这些特征。", CAPTION))
    items.extend([CondPageBreak(86), paragraph(f"GO 注释（{len(annotation.go_terms)}）", SUBSECTION)])
    if annotation.go_terms:
        items.append(table(["GO 编号及术语", "分类", "来源和证据"], [
            [f"{item.id} · {item.term}", GO_NAMES[item.aspect],
             " · ".join([*item.assignments, _evidence_label(item.evidence)])] for item in annotation.go_terms
        ], [0.49, 0.16, 0.35]))
    else:
        items.append(paragraph("该参考条目暂无 GO 注释。", CAPTION))
    return items


def _structures(report: ReportSnapshot) -> list:
    items = [CondPageBreak(130), paragraph("三维结构与可信度", SECTION)]
    if not report.structures:
        return items + [paragraph("当前任务尚无已保存的三维结构。", CAPTION)]
    for structure in report.structures:
        artifact = structure.artifact
        source = STRUCTURE_SOURCES[artifact.source]
        version = f" · 模型版本 {artifact.version}" if artifact.version is not None else ""
        items.append(KeepTogether([
            paragraph(artifact.label, SUBSECTION),
            source_link(source + version, structure.source_url) if structure.source_url else paragraph(source, CAPTION),
            paragraph(f"{artifact.chain_count} 条链 · {len(artifact.residues):,} 个蛋白质残基 · {artifact.atom_count:,} 个原子", CAPTION),
        ]))
        if score := structure.plddt:
            items.append(KeepTogether([
                paragraph(f"平均 pLDDT {score.mean:.2f} / 100 · 覆盖 {score.scored_residues} / {len(artifact.residues)} 个残基", SUBSECTION),
                paragraph(f"{artifact.confidence_source or '结构附带的 pLDDT'}。较高的 pLDDT 表示更高的局部可信度。", CAPTION),
                horizontal_chart([(band.label, band.count / score.scored_residues,
                                   f"{band.count} aa · {band.count / score.scored_residues:.1%}", index < 2)
                                  for index, band in enumerate(score.bands)]),
            ]))
        else:
            items.append(paragraph("该结构来源未提供 pLDDT。", CAPTION))
        if structure.pae:
            items.append(pae_chart(structure.pae))
        else:
            items.append(paragraph("PAE 超出保存尺寸上限。" if artifact.pae_status == "too_large" else "该结构未保存 PAE。", CAPTION))
    return items


def _secondary(report: ReportSnapshot) -> list:
    items = [CondPageBreak(141 if report.secondary_structures else 65), paragraph("二级结构", SECTION)]
    if not report.secondary_structures:
        return items + [paragraph("当前任务尚无已保存的二级结构结果。", CAPTION)]
    for summary in report.secondary_structures:
        result = summary.result
        title = (f"S4PRED {result.method_version} · 序列预计算预测" if result.source == "s4pred"
                 else f"DSSP {result.method_version} · 三维坐标提取 · {summary.artifact_label or result.artifact_id}")
        classified = sum(summary.counts.values())
        items.append(KeepTogether([
            paragraph(title, SUBSECTION), source_link("方法来源", result.source_url),
            paragraph(f"已分类 {classified} / {len(result.residues)} 个位置；比例按已分类残基计算。", CAPTION),
            horizontal_chart([(SECONDARY_NAMES[state], count / classified if classified else 0,
                               f"{count} aa · {count / classified:.1%}" if classified else f"{count} aa", state == "H")
                              for state, count in summary.counts.items()]),
        ]))
    return items


def _localization(report: ReportSnapshot) -> list:
    items = []
    if prediction := report.localization_prediction:
        ordered = sorted(prediction.scores, key=lambda item: item.probability, reverse=True)
        items.append(KeepTogether([
            paragraph("亚细胞定位", SECTION),
            paragraph(f"{prediction.model} · 序列预计算预测", SUBSECTION),
            source_link(f"{prediction.accession} · {prediction.organism} · 已发布模型结果", prediction.source_url),
            paragraph("各区室独立打分。青色与星号标识模型报告的定位标签。", CAPTION),
            horizontal_chart([(LOCATION_NAMES[item.compartment], item.probability,
                               f"{item.probability:.2%}{' *' if item.predicted else ''}", item.predicted) for item in ordered]),
        ]))
    else:
        items.extend([CondPageBreak(125), paragraph("亚细胞定位", SECTION),
                      paragraph("当前序列暂无可用的模型定位预测。", CAPTION)])
    if annotation := report.localization_annotation:
        items.extend([
            CondPageBreak(108 if annotation.groups else 62),
            paragraph("UniProtKB 定位注释", SUBSECTION),
            source_link(f"{annotation.accession} · {annotation.uniprot_release or '发布版本未列出'}",
                        f"https://www.uniprot.org/uniprotkb/{quote(annotation.accession, safe='')}/entry#subcellular_location"),
        ])
        if not annotation.groups:
            items.append(paragraph("该条目暂无专门的亚细胞定位注释。", CAPTION))
        for group in annotation.groups:
            if group.molecule:
                items.append(paragraph(group.molecule, CAPTION))
            if group.locations:
                items.append(table(["数据库定位术语", "证据"], [
                    [" · ".join(term.name for term in (entry.location, entry.topology, entry.orientation) if term),
                     _evidence_label([evidence for term in (entry.location, entry.topology, entry.orientation) if term
                                      for evidence in term.evidence])] for entry in group.locations
                ], [0.48, 0.52]))
            items.extend(paragraph(f"{note.text} · {_evidence_label(note.evidence)}", CAPTION) for note in group.notes)
    else:
        items.append(paragraph("当前任务尚无已保存的 UniProtKB 定位注释。", CAPTION))
    return items


def _page_frame(canvas, document) -> None:
    width, height = A4
    canvas.saveState()
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN, height - 42, width - MARGIN, height - 42)
    canvas.line(MARGIN, 39, width - MARGIN, 39)
    canvas.setFillColor(TEAL)
    canvas.setFont(FONT, 9)
    canvas.drawString(MARGIN, height - 35, "ProtInsight / ANALYSIS REPORT")
    canvas.setFillColor(MUTED)
    canvas.setFont(FONT, 8)
    canvas.drawString(MARGIN, 25, "蛋白质分析工作台")
    canvas.drawRightString(width - MARGIN, 25, f"第 {document.page} 页")
    canvas.restoreState()


def render_report_pdf(report: ReportSnapshot) -> bytes:
    with PDF_LOCK:
        if FONT not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(FONT, BytesIO(decompress(FONT_FILE.read_bytes()))))
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN,
                                topMargin=53, bottomMargin=48, title="ProtInsight 蛋白质综合分析报告", author="ProtInsight")
        story = _basic_info(report) + _sequence(report) + _functional(report) + _structures(report) + _secondary(report) + _localization(report)
        doc.build(story, onFirstPage=_page_frame, onLaterPages=_page_frame)
        return buffer.getvalue()
