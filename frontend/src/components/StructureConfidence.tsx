import { useEffect, useRef, useState } from "react";
import type { PointerEvent } from "react";
import { getPae } from "../structures-api";
import type { PredictedError, StructureArtifact } from "../structures-api";

const bands = [
  { label: "很高", min: 90, max: 101, range: "≥ 90", color: "#4e79f7" },
  { label: "较高", min: 70, max: 90, range: "70–<90", color: "#39dceb" },
  { label: "较低", min: 50, max: 70, range: "50–<70", color: "#ffe26d" },
  { label: "很低", min: 0, max: 50, range: "< 50", color: "#f38a54" },
];
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });

export function StructureConfidence({ artifact }: { artifact: StructureArtifact }) {
  const scores = artifact.residues.flatMap(({ plddt }) => plddt === null ? [] : [plddt]);
  return (
    <div className="structure-confidence">
      <section className="panel dashboard-card" aria-labelledby="plddt-heading">
        <h2 id="plddt-heading">pLDDT 局部可信度</h2>
        {scores.length ? (
          <>
            <div className="confidence-score">
              <strong>{number.format(scores.reduce((total, value) => total + value, 0) / scores.length)}</strong>
              <span>平均 pLDDT · {scores.length} 个残基</span>
            </div>
            <ul className="plddt-bands">
              {bands.map(({ label, min, max, range, color }) => {
                const count = scores.filter((score) => score >= min && score < max).length;
                return (
                  <li key={label}>
                    <span><i style={{ background: color }} />{label} <small>{range}</small></span>
                    <strong>{count}</strong><small>{number.format(count / scores.length * 100)}%</small>
                  </li>
                );
              })}
            </ul>
            <p className="sequence-source">{artifact.confidence_source}</p>
            <p className="muted state-message">pLDDT 反映残基附近的结构可靠程度，数值越高表示局部预测越可信。</p>
          </>
        ) : <p className="muted">当前结构来源未提供 pLDDT。</p>}
      </section>
      <section className="panel dashboard-card" aria-labelledby="pae-heading">
        <h2 id="pae-heading">PAE 预测对齐误差</h2>
        {artifact.pae_status === "available"
          ? <PaeHeatmap artifact={artifact} />
          : <p className="muted">{artifact.pae_status === "too_large"
            ? "PAE 超出本地热图的大小上限。"
            : "当前结构来源未提供 PAE。"}</p>}
      </section>
    </div>
  );
}

function PaeHeatmap({ artifact }: { artifact: StructureArtifact }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [data, setData] = useState<PredictedError | null>(null);
  const [failed, setFailed] = useState(false);
  const [hover, setHover] = useState<{ row: number; col: number } | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    void getPae(artifact, controller.signal).then(
      (result) => { if (!controller.signal.aborted) setData(result); },
      () => { if (!controller.signal.aborted) setFailed(true); },
    );
    return () => controller.abort();
  }, [artifact]);

  useEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (!context || !data) return;
    const length = data.matrix.length;
    const pixels = context.createImageData(length, length);
    data.matrix.forEach((row, y) => row.forEach((value, x) => {
      const intensity = Math.min(1, value / data.max_error);
      const offset = (y * length + x) * 4;
      pixels.data[offset] = 40 - (intensity * 32);
      pixels.data[offset + 1] = 201 - (intensity * 180);
      pixels.data[offset + 2] = 166 - (intensity * 123);
      pixels.data[offset + 3] = 255;
    }));
    context.putImageData(pixels, 0, 0);
  }, [data]);

  if (failed) return <p className="error" role="alert">无法读取已保存的 PAE。</p>;
  if (!data) return <p className="muted" role="status">载入 PAE 矩阵…</p>;
  const size = data.matrix.length;

  function inspect(event: PointerEvent<HTMLCanvasElement>) {
    const frame = event.currentTarget.getBoundingClientRect();
    const cell = (offset: number, width: number) => Math.max(0, Math.min(size - 1, Math.floor(offset / width * size)));
    setHover({ row: cell(event.clientY - frame.top, frame.height), col: cell(event.clientX - frame.left, frame.width) });
  }

  return (
    <div className="pae-plot">
      <canvas ref={canvas} width={size} height={size} role="img"
        aria-label={`${size} × ${size} 残基预测对齐误差热图，单位 Å`} onPointerMove={inspect}
        onPointerLeave={() => setHover(null)} />
      <div className="pae-legend"><span>0 Å</span><i /><span>{number.format(data.max_error)} Å</span></div>
      <p className="muted state-message">
        {hover
          ? `对齐残基 ${hover.col + data.sequence_start} 后，残基 ${hover.row + data.sequence_start} 的预期误差为 ${number.format(data.matrix[hover.row][hover.col])} Å。`
          : `残基 ${data.sequence_start}–${data.sequence_start + size - 1}。横轴为对齐残基，纵轴为误差残基。`}
      </p>
    </div>
  );
}
