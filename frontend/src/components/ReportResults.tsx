import { ArrowRight, Download, ExternalLink } from "lucide-react";
import { useEffect, useRef } from "react";
import { Link } from "react-router";
import type { AnalysisTask, FunctionalAnnotation, SequenceAnalysis } from "../api";
import type { PaeSummary, ReportSnapshot, ReportStructure, ReportSecondary } from "../report-api";
import { structureFile, structureSources } from "../structures-api";
import { taskDestination } from "../task-context";
import { LocalizationEvidence, LocalizationScores } from "./LocalizationResults";

const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const date = new Intl.DateTimeFormat("zh-CN", { dateStyle: "medium" });
const stateLabels = { H: "H 螺旋", E: "E 折叠", C: "C 卷曲" };
const goAspect = { F: "分子功能", P: "生物过程", C: "细胞组分" };

export function ReportResults({ report }: { report: ReportSnapshot }) {
  const taskId = report.task.id;
  return (
    <>
      <BasicInfo task={report.task} />
      <div className="report-grid">
        <SequenceSummary data={report.sequence_analysis} taskId={taskId} />
        <FunctionalSummary data={report.functional_annotation} taskId={taskId} />
      </div>
      <section className="panel dashboard-card report-section" aria-labelledby="report-structures-title">
        <div className="sequence-section-heading">
          <h2 id="report-structures-title">三维结构与可信度</h2>
          <ModuleLink path="/structure" taskId={taskId}>三维结构页</ModuleLink>
        </div>
        {report.structures.length ? report.structures.map((structure) => <StructureSummary key={structure.artifact.id} data={structure} />)
          : <p className="muted">当前任务尚无已保存的三维结构。</p>}
      </section>
      <section className="panel dashboard-card report-section" aria-labelledby="report-secondary-title">
        <div className="sequence-section-heading">
          <h2 id="report-secondary-title">二级结构</h2>
          <ModuleLink path="/secondary-structure" taskId={taskId}>二级结构页</ModuleLink>
        </div>
        {report.secondary_structures.length
          ? <div className="report-grid">{report.secondary_structures.map((summary) => (
            <SecondarySummary key={summary.result.artifact_id ?? "s4pred"} data={summary} />
          ))}</div> : <p className="muted">当前任务尚无已保存的二级结构结果。</p>}
      </section>
      <section className="report-localization" aria-labelledby="report-localization-title">
        <div className="sequence-section-heading">
          <h2 id="report-localization-title">亚细胞定位</h2>
          <ModuleLink path="/localization" taskId={taskId}>亚细胞定位页</ModuleLink>
        </div>
        <div className="localization-columns">
          {report.localization_prediction ? <LocalizationScores prediction={report.localization_prediction} />
            : <section className="panel dashboard-card report-empty"><h3>模型预测</h3>
              <p className="muted">当前序列暂无可用的模型定位预测。</p></section>}
          <LocalizationEvidence annotation={report.localization_annotation} />
        </div>
      </section>
    </>
  );
}

function ModuleLink({ path, taskId, children }: { path: string; taskId: string; children: string }) {
  return <Link className="report-link" to={taskDestination(path, taskId)}>{children} <ArrowRight size={14} aria-hidden="true" /></Link>;
}

function BasicInfo({ task }: { task: AnalysisTask }) {
  const title = task.name || task.fasta_id || task.accession || "当前蛋白质";
  return (
    <section className="panel dashboard-card report-section" aria-labelledby="report-basic-title">
      <div className="sequence-section-heading">
        <h2 id="report-basic-title">蛋白质基本信息</h2>
        <span className="sequence-source">任务创建于 {date.format(new Date(task.created_at))}</span>
      </div>
      <p className="report-task-name">{title}</p>
      <dl className="report-kv">
        <div><dt>序列长度</dt><dd>{number.format(task.sequence.length)} aa</dd></div>
        <div><dt>FASTA 标识</dt><dd>{task.fasta_id ?? "文本输入"}</dd></div>
        <div><dt>输入 accession</dt><dd>{task.accession ?? "—"}</dd></div>
        <div><dt>输入物种</dt><dd>{task.organism ?? "—"}</dd></div>
      </dl>
    </section>
  );
}

function SequenceSummary({ data, taskId }: { data: SequenceAnalysis | null; taskId: string }) {
  return (
    <section className="panel dashboard-card report-section" aria-labelledby="report-sequence-title">
      <div className="sequence-section-heading">
        <h2 id="report-sequence-title">氨基酸组成与理化性质</h2>
        <ModuleLink path="/sequence" taskId={taskId}>序列分析页</ModuleLink>
      </div>
      {data ? <>
        <span className="sequence-source">Biopython {data.biopython_version} · ProtParam</span>
        <dl className="report-kv">
          <div><dt>理论分子量</dt><dd>{number.format(data.molecular_weight_da)} Da</dd></div>
          <div><dt>理论等电点</dt><dd>{number.format(data.isoelectric_point)}</dd></div>
          <div><dt>疏水性指数</dt><dd>{number.format(data.gravy)}</dd></div>
          <div><dt>不稳定指数</dt><dd>{number.format(data.instability_index)}</dd></div>
          <div><dt>芳香族残基比例</dt><dd>{number.format(data.aromaticity_percentage)}%</dd></div>
        </dl>
        <Composition data={data.composition} />
      </> : <p className="muted">当前任务尚无已保存的序列分析。</p>}
    </section>
  );
}

function Composition({ data }: { data: SequenceAnalysis["composition"] }) {
  const largest = Math.max(1, ...data.map(({ count }) => count));
  return (
    <figure className="report-composition">
      <figcaption>氨基酸组成 · 残基数（0–{largest}）</figcaption>
      <ul aria-label="各类氨基酸残基数">
        {data.map(({ residue, count }) => (
          <li key={residue} aria-label={`${residue} ${count} 个残基`} title={`${residue} · ${count} aa`}>
            <div className="report-aa-column" aria-hidden="true"><i style={{ height: `${count / largest * 100}%` }} /></div>
            <span aria-hidden="true">{residue}</span>
          </li>
        ))}
      </ul>
    </figure>
  );
}

function FunctionalSummary({ data, taskId }: { data: FunctionalAnnotation | null; taskId: string }) {
  return (
    <section className="panel dashboard-card report-section" aria-labelledby="report-function-title">
      <div className="sequence-section-heading">
        <h2 id="report-function-title">功能结构域与 GO 注释</h2>
        <ModuleLink path="/annotation" taskId={taskId}>功能注释页</ModuleLink>
      </div>
      {data ? <>
        <p><strong>{data.protein_name}</strong></p>
        <a className="report-link" href={`https://www.uniprot.org/uniprotkb/${encodeURIComponent(data.accession)}/entry`}
          target="_blank" rel="noreferrer">UniProtKB {data.accession} <ExternalLink size={13} aria-hidden="true" /></a>
        <span className="sequence-source">
          {[data.uniprot_release && `UniProtKB ${data.uniprot_release}`,
            data.interpro_release && `InterPro ${data.interpro_release}`].filter(Boolean).join(" · ")}
        </span>
        {data.interpro_status !== "matched" && <p className="muted">{data.interpro_status === "sequence_mismatch"
          ? "InterPro 参考序列与任务不同。" : "InterPro 暂无匹配记录。"}</p>}
        <details className="report-detail">
          <summary>结构域与特征（{data.features.length}）</summary>
          {data.features.length ? <ul>{data.features.map((entry, index) => (
            <li key={`${entry.id}-${index}`}><strong>{entry.name}</strong>
              <span>{entry.source} · {entry.id} · {entry.ranges.map(({ start, end }) => start === end ? start : `${start}–${end}`).join(", ")}</span>
            </li>
          ))}</ul> : <p className="muted">已获取的数据库记录未列出结构域或特征。</p>}
        </details>
        <details className="report-detail">
          <summary>GO 注释（{data.go_terms.length}）</summary>
          {data.go_terms.length ? <ul>{data.go_terms.map((entry) => (
            <li key={entry.id}><strong>{entry.term}</strong><span>{goAspect[entry.aspect]} · {entry.id}</span></li>
          ))}</ul> : <p className="muted">该参考条目暂无 GO 注释。</p>}
        </details>
      </> : <p className="muted">当前任务尚无已保存的功能注释。</p>}
    </section>
  );
}

function StructureSummary({ data }: { data: ReportStructure }) {
  const { artifact, plddt, pae } = data;
  const source = structureSources[artifact.source];
  return (
    <article className="report-structure">
      <div className="sequence-section-heading">
        <h3>{artifact.label}</h3>
        {data.source_url ? <a className="report-link" href={data.source_url} target="_blank" rel="noreferrer">
          {source} <ExternalLink size={13} aria-hidden="true" />
        </a> : <span className="sequence-source">{source}</span>}
      </div>
      <p className="muted">{artifact.version !== null && `模型版本 ${artifact.version} · `}
        {artifact.chain_count} 条链 · {number.format(artifact.residues.length)} 个残基 · {number.format(artifact.atom_count)} 个原子
      </p>
      <div className="report-action-list">
        {artifact.formats.map((format) => <a className="button button-compact button-outline" download key={format}
          href={structureFile(artifact, format)}><Download size={14} aria-hidden="true" /> {format === "pdb" ? "PDB" : "mmCIF"}</a>)}
        {pae && <a className="report-link" href={pae.matrix_url} target="_blank" rel="noreferrer">
          PAE 原始矩阵 <ExternalLink size={13} aria-hidden="true" />
        </a>}
      </div>
      <div className="report-grid report-confidence">
        <div>
          <h4>pLDDT 局部可信度</h4>
          {plddt ? <>
            <p><strong>{number.format(plddt.mean)}</strong> / 100 · 覆盖 {plddt.scored_residues} / {artifact.residues.length} 个残基</p>
            <Proportions values={plddt.bands} total={plddt.scored_residues} />
            <p className="sequence-source">{artifact.confidence_source}</p>
          </> : <p className="muted">该结构来源未提供 pLDDT。</p>}
        </div>
        <div>
          <h4>PAE 预测对齐误差</h4>
          {pae ? <PaePreview summary={pae} /> : <p className="muted">{artifact.pae_status === "too_large"
            ? "PAE 超出保存尺寸上限。" : "该结构未保存 PAE。"}</p>}
        </div>
      </div>
    </article>
  );
}

function PaePreview({ summary }: { summary: PaeSummary }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const size = summary.interval_means.length;
  useEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (!context) return;
    const image = context.createImageData(size, size);
    summary.interval_means.forEach((row, y) => row.forEach((value, x) => {
      const strength = Math.min(1, value / summary.max_error);
      image.data.set([54 - 35 * strength, 188 - 148 * strength, 158 - 100 * strength, 255], (y * size + x) * 4);
    }));
    context.putImageData(image, 0, 0);
  }, [size, summary]);
  return (
    <figure className="report-pae">
      <canvas ref={canvas} width={size} height={size} role="img"
        aria-label={`${summary.length} × ${summary.length} 残基 PAE 的区间均值概览`} />
      <figcaption>
        <span>{summary.length} × {summary.length} 残基</span>
        <p className="muted">横轴为对齐残基，纵轴为误差残基。色值为原始矩阵区间均值。</p>
        <span className="report-pae-scale">0 Å <i aria-hidden="true" /> {number.format(summary.max_error)} Å</span>
      </figcaption>
    </figure>
  );
}

function SecondarySummary({ data }: { data: ReportSecondary }) {
  const { result, counts, unassigned } = data;
  const sequence = result.source === "s4pred";
  const assigned = counts.H + counts.E + counts.C;
  const values = (["H", "E", "C"] as const).map((state) => ({ label: stateLabels[state], count: counts[state] }));
  return (
    <article className="report-structure report-section">
      <h3>{sequence ? "S4PRED 序列预计算预测" : "DSSP 三维坐标提取"}</h3>
      <p className="muted">{result.method_version} · {sequence ? result.accession : data.artifact_label || "任务结构"}</p>
      <Proportions values={values} total={assigned} />
      <div className="sequence-section-heading">
        <span className="sequence-source">已分类 {assigned} / {result.residues.length} 个位置{unassigned ? ` · ${unassigned} 个未归类` : ""}</span>
        <a className="report-link" href={result.source_url} target="_blank" rel="noreferrer">方法来源 <ExternalLink size={13} aria-hidden="true" /></a>
      </div>
    </article>
  );
}

function Proportions({ values, total }: { values: { label: string; count: number }[]; total: number }) {
  return (
    <ul className="report-proportions">
      {values.map(({ label, count }) => (
        <li key={label}>
          <span>{label}</span><i aria-hidden="true"><span style={{ width: `${total ? count / total * 100 : 0}%` }} /></i>
          <strong>{count} aa</strong><small>{total ? percent.format(count / total) : "—"}</small>
        </li>
      ))}
    </ul>
  );
}
