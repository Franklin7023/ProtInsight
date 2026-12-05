import { useEffect, useId, useRef } from "react";
import type { ResidueRange } from "../api";

const RESIDUES_PER_ROW = 60;
const EMPTY_RANGES: ResidueRange[] = [];

export function SequenceViewer({ sequence, highlights = EMPTY_RANGES }: {
  sequence: string;
  highlights?: ResidueRange[];
}) {
  const headingId = useId();
  const reader = useRef<HTMLDivElement>(null);
  const rowCount = Math.ceil(sequence.length / RESIDUES_PER_ROW);
  const selected = new Uint8Array(sequence.length);
  for (const { start, end } of highlights) selected.fill(1, start - 1, end);

  useEffect(() => {
    const container = reader.current;
    const firstMark = container?.querySelector("mark");
    if (!container || !firstMark) return;
    container.scrollTop += firstMark.getBoundingClientRect().top - container.getBoundingClientRect().top - 16;
  }, [highlights, sequence]);

  return (
    <section className="panel dashboard-card" aria-labelledby={headingId}>
      <div className="sequence-section-heading">
        <h2 id={headingId}>氨基酸序列</h2>
        <span className="sequence-source">从 1 开始编号</span>
      </div>
      <div className="sequence-reader" ref={reader} tabIndex={0} role="region" aria-label="带编号的残基序列">
        {Array.from({ length: rowCount }, (_, row) => {
          const offset = row * RESIDUES_PER_ROW;
          const residues = sequence.slice(offset, offset + RESIDUES_PER_ROW);
          return (
            <div className="sequence-row" key={offset}>
              <span className="sequence-position">{offset + 1}</span>
              <code>{residues.match(/.{1,10}/g)?.map((chunk, index) => (
                <span key={index}>{renderChunk(chunk, offset + index * 10, selected)}</span>
              ))}</code>
              <span className="sequence-position">{offset + residues.length}</span>
            </div>
          );
        })}
      </div>
    </section>
  );
}

function renderChunk(chunk: string, offset: number, selected: Uint8Array) {
  const pieces = [];
  let start = 0;
  for (let end = 1; end <= chunk.length; end += 1) {
    if (end !== chunk.length && selected[offset + end] === selected[offset + start]) continue;
    const text = chunk.slice(start, end);
    pieces.push(selected[offset + start] ? <mark key={start}>{text}</mark> : text);
    start = end;
  }
  return pieces;
}
