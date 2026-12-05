import { ChevronLeft, ChevronRight, ExternalLink } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import type { AnalysisTask } from "../api";
import type { SecondaryClass, SecondaryResidue, SecondaryResult } from "../secondary-api";

const states = ["H", "E", "C"] as const;
const stateLabels = { H: "α-螺旋", E: "β-折叠", C: "无规卷曲" };
const dsspLabels: Record<string, string> = {
  H: "α-螺旋", G: "3₁₀ 螺旋", I: "π 螺旋", E: "β-折叠", B: "孤立 β 桥",
  T: "转角", S: "弯曲", P: "聚脯氨酸 II 螺旋", "-": "无规则结构",
};
const pageSize = 120;
const blockSize = 10;
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });

interface TrackPoint {
  aminoAcid: string;
  position: string;
  residue?: SecondaryResidue;
}

export function SecondaryStructureResults({ task, result }: { task: AnalysisTask; result: SecondaryResult }) {
  const [selectedChain, setSelectedChain] = useState<string | null>(null);
  const fromStructure = result.source === "dssp";
  const chains = useMemo(() => Array.from(new Set(result.residues.map(({ chain }) => chain ?? ""))), [result]);
  const chain = selectedChain ?? chains[0];
  const residues = useMemo(() => fromStructure
    ? result.residues.filter((residue) => residue.chain === chain) : result.residues,
  [chain, fromStructure, result]);
  const mapped = residues.some(({ task_position }) => task_position !== null);

  const points = useMemo<TrackPoint[]>(() => {
    if (!mapped) return residues.map((residue) => ({
      aminoAcid: residue.amino_acid, position: `${residue.number}${residue.insertion_code}`, residue,
    }));
    const byPosition = new Map(residues.map((residue) => [residue.task_position, residue]));
    return Array.from(task.sequence, (aminoAcid, index) => ({
      aminoAcid, position: String(index + 1), residue: byPosition.get(index + 1),
    }));
  }, [mapped, residues, task.sequence]);

  return (
    <>
      <section className="panel dashboard-card secondary-overview" aria-labelledby="secondary-stats-title">
        <div className="sequence-section-heading">
          <h2 id="secondary-stats-title">二级结构组成</h2>
          <a className="secondary-method" href={result.source_url} target="_blank" rel="noreferrer">
            {fromStructure ? `DSSP ${result.method_version} · 三维坐标提取`
              : `S4PRED ${result.method_version} · ${result.accession} 序列预计算`}
            <ExternalLink size={13} aria-hidden="true" />
          </a>
        </div>
        {fromStructure && <div className="structure-selector">
          <label htmlFor="secondary-chain">结构链</label>
          <select id="secondary-chain" value={chain} onChange={(event) => setSelectedChain(event.target.value)}>
            {chains.map((value) => <option key={value} value={value}>{value || "无链 ID"}</option>)}
          </select>
        </div>}
        <Composition points={points} />
        {fromStructure && <p className="muted secondary-mapping">
          三分类规则为 H/G/I → H，E/B → E，T/S/P 和无规则结构 → C。轨道保留原始 DSSP 代码。
        </p>}
      </section>
      <SequenceTrack key={chain} points={points} mapped={mapped} fromStructure={fromStructure} />
    </>
  );
}

function Composition({ points }: { points: TrackPoint[] }) {
  const counts: Record<SecondaryClass, number> = { H: 0, E: 0, C: 0 };
  for (const { residue } of points) {
    if (residue?.state) counts[residue.state]++;
  }
  const classified = counts.H + counts.E + counts.C;
  return (
    <>
      <div className="secondary-ratio" aria-hidden="true">
        {states.map((state) => counts[state] > 0 && (
          <span key={state} data-state={state} style={{ flexGrow: counts[state] }} />
        ))}
      </div>
      <dl className="secondary-metrics">
        {states.map((state) => (
          <div key={state} className="secondary-metric" data-state={state}>
            <dt><span aria-hidden="true">{state}</span> {stateLabels[state]}</dt>
            <dd><strong>{counts[state]}</strong> <span>aa</span><span>{classified ? percent.format(counts[state] / classified) : "—"}</span></dd>
          </div>
        ))}
      </dl>
      <p className="muted secondary-mapping">
        已分类 {classified} / {points.length} 个位置。比例以已分类残基为分母，灰色表示未归类。
      </p>
    </>
  );
}

function SequenceTrack({ points, mapped, fromStructure }: {
  points: TrackPoint[]; mapped: boolean; fromStructure: boolean;
}) {
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState(0);
  const trackRef = useRef<HTMLDivElement | null>(null);
  const start = page * pageSize;
  const current = points.slice(start, start + pageSize);
  const active = points[selected];
  const lastPage = Math.ceil(points.length / pageSize) - 1;

  function changePage(next: number) {
    setPage(next);
    setSelected(next * pageSize);
  }

  function move(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const change = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!change) return;
    event.preventDefault();
    const next = index + change;
    if (next < start || next >= start + current.length) return;
    setSelected(next);
    trackRef.current?.querySelector<HTMLButtonElement>(`[data-index="${next}"]`)?.focus();
  }

  return (
    <section className="panel dashboard-card secondary-track-card" aria-labelledby="secondary-track-title">
      <div className="sequence-section-heading">
        <h2 id="secondary-track-title">{fromStructure ? "二级结构分配轨道" : "二级结构预测轨道"}</h2>
        <span className="sequence-source">{mapped ? "任务序列 · 1-based" : "结构链 · 原始残基编号"}</span>
      </div>
      <p className="muted">{mapped
        ? "上排为氨基酸，下排为结构类别。选择位置查看残基详情。"
        : "轨道按结构文件中的链和残基编号排列，当前链没有对应的任务序列坐标。"}</p>
      <div className="secondary-track" ref={trackRef} role="group" aria-label="氨基酸与二级结构轨道">
        {Array.from({ length: Math.ceil(current.length / blockSize) }, (_, group) => {
          const offset = group * blockSize;
          const block = current.slice(offset, offset + blockSize);
          return (
            <div className="secondary-track-block" key={start + offset}>
              <span className="secondary-tick" aria-hidden="true">{block[0].position}</span>
              <div>
                {block.map((point, blockIndex) => {
                  const index = start + offset + blockIndex;
                  const state = point.residue?.state;
                  const label = state ? stateLabels[state] : "未归类";
                  return (
                    <button type="button" key={index} data-index={index} data-state={state ?? "missing"}
                      aria-label={`${point.position} ${point.aminoAcid} ${label}`} aria-pressed={selected === index}
                      title={`${point.position} · ${point.aminoAcid} · ${label}`} tabIndex={selected === index ? 0 : -1}
                      onClick={() => setSelected(index)} onKeyDown={(event) => move(event, index)}>
                      <span aria-hidden="true">{point.aminoAcid}</span><span aria-hidden="true">{state ?? "·"}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>
      {lastPage > 0 && <div className="secondary-pagination">
        <button type="button" className="button button-compact button-outline" aria-label="上一段" disabled={page === 0}
          onClick={() => changePage(page - 1)}><ChevronLeft size={16} aria-hidden="true" /></button>
        <span>{page + 1} / {lastPage + 1} 段</span>
        <button type="button" className="button button-compact button-outline" aria-label="下一段" disabled={page === lastPage}
          onClick={() => changePage(page + 1)}><ChevronRight size={16} aria-hidden="true" /></button>
      </div>}
      {active && <ResidueDetails point={active} mapped={mapped} fromStructure={fromStructure} />}
    </section>
  );
}

function ResidueDetails({ point, mapped, fromStructure }: { point: TrackPoint; mapped: boolean; fromStructure: boolean }) {
  const residue = point.residue;
  const dsspCode = residue?.dssp_code;
  const state = residue?.state;
  return (
    <dl className="secondary-details" aria-live="polite">
      <div><dt>{mapped ? "任务位置" : "结构残基"}</dt><dd>{point.position} · {point.aminoAcid}</dd></div>
      <div><dt>二级结构</dt><dd>{state ? stateLabels[state] : "未归类"}</dd></div>
      {fromStructure && <>
        {mapped && <div><dt>结构残基</dt><dd>{residue ? `${residue.chain || "无链 ID"} / ${residue.number}${residue.insertion_code}` : "无坐标"}</dd></div>}
        <div><dt>DSSP 原始代码</dt><dd>{dsspCode ? `${dsspCode} · ${dsspLabels[dsspCode] ?? "原始类型"}` : "—"}</dd></div>
      </>}
      {residue?.prediction_score != null && <div><dt>S4PRED 模型概率</dt><dd>{percent.format(residue.prediction_score)}</dd></div>}
    </dl>
  );
}
