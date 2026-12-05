import { ArrowUpRight } from "lucide-react";
import { useState } from "react";
import type {
  AnnotationEvidence, FeatureAnnotation, FunctionalAnnotation, GoAnnotation, ResidueRange,
} from "../api";
import { SequenceViewer } from "./SequenceViewer";

const goAspects = [
  { id: "F", label: "分子功能", color: "#39dceb" },
  { id: "P", label: "生物过程", color: "#79a5ff" },
  { id: "C", label: "细胞组分", color: "#37e2b5" },
] as const;

const featureKinds: Record<string, string> = {
  family: "家族",
  homologous_superfamily: "同源超家族",
  domain: "结构域",
  repeat: "重复单元",
  conserved_site: "保守位点",
  active_site: "活性位点",
  binding_site: "结合位点",
  ptm: "修饰位点",
  site: "功能位点",
};

const interproMessages = {
  matched: "",
  not_found: "InterPro 未收录该蛋白质，可查看 UniProtKB 注释。",
  sequence_mismatch: "InterPro 参考序列无法与当前任务完全匹配。页面仅显示坐标可验证的 UniProtKB 注释。",
};

const formatPosition = ({ start, end }: ResidueRange) => start === end ? String(start) : `${start}–${end}`;
const familyKinds = new Set(["family", "homologous_superfamily"]);
const isSite = (feature: FeatureAnnotation) => feature.kind.endsWith("site") || feature.kind === "ptm";
const featureTitle = (kind: string) => featureKinds[kind] ?? kind;
const dateTime = new Intl.DateTimeFormat("zh-CN", { dateStyle: "medium", timeStyle: "short" });

export function AnnotationResults({ result, sequence }: { result: FunctionalAnnotation; sequence: string }) {
  const [selectedId, setSelectedId] = useState<string | null>(
    () => result.features.find(({ kind, ranges }) => kind === "domain" && ranges.length > 0)?.id ?? null,
  );
  const selected = result.features.find(({ id }) => id === selectedId);
  const counts = [
    { name: "家族与超家族", value: result.features.filter(({ kind }) => familyKinds.has(kind)).length },
    { name: "结构域与重复", value: result.features.filter(({ kind }) => kind === "domain" || kind === "repeat").length },
    { name: "保守与功能位点", value: result.features.filter(isSite).length },
    { name: "GO 术语", value: result.go_terms.length },
  ];

  return (
    <>
      <section className="panel dashboard-card annotation-identity" aria-labelledby="annotation-reference-heading">
        <div className="sequence-section-heading">
          <h2 id="annotation-reference-heading">{result.protein_name}</h2>
          <a className="annotation-link" target="_blank" rel="noreferrer"
            href={`https://www.uniprot.org/uniprotkb/${result.accession}/entry`}>
            UniProtKB {result.accession}<ArrowUpRight size={14} aria-hidden="true" />
          </a>
        </div>
        <p className="muted annotation-provenance">
          {[result.organism, result.entry_type, `${result.sequence_length} aa · 序列完全匹配`].filter(Boolean).join(" · ")}
        </p>
        <p className="sequence-source">
          UniProtKB {result.uniprot_release ?? "版本未提供"}
          {result.uniprot_entry_version === null ? "" : `，条目 v${result.uniprot_entry_version}`}
          {" · "}InterPro {result.interpro_release ?? "版本未提供"}
          {" · "}<time dateTime={result.retrieved_at}>{dateTime.format(new Date(result.retrieved_at))}</time>
        </p>
        {interproMessages[result.interpro_status] && (
          <p className="state-message muted">{interproMessages[result.interpro_status]}</p>
        )}
        <dl className="annotation-counts">
          {counts.map(({ name, value }) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}
        </dl>
      </section>

      <FeatureTracks result={result} selectedId={selectedId}
        onSelect={(id) => setSelectedId((previous) => previous === id ? null : id)} />
      {selected && (
        <p className="annotation-selection" aria-live="polite">
          已选区段 · {selected.name}（{selected.ranges.map(formatPosition).join("、")}）
        </p>
      )}
      <SequenceViewer sequence={sequence} highlights={selected?.ranges} />
      <GoResults terms={result.go_terms} />
      <RelatedDatabases references={result.references} />
    </>
  );
}

function FeatureTracks({ result, selectedId, onSelect }: {
  result: FunctionalAnnotation;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const groups = [
    { label: "家族与超家族", match: (feature: FeatureAnnotation) => familyKinds.has(feature.kind) },
    { label: "结构域与重复", match: (feature: FeatureAnnotation) => feature.kind === "domain" || feature.kind === "repeat" },
    { label: "保守与功能位点", match: isSite },
  ];
  const grouped = groups.map(({ label, match }) => ({ label, items: result.features.filter(match) }));
  const other = result.features.filter((feature) => groups.every(({ match }) => !match(feature)));
  if (other.length) grouped.push({ label: "其他 InterPro 条目", items: other });

  return (
    <section className="panel dashboard-card" aria-labelledby="feature-tracks-heading">
      <div className="sequence-section-heading">
        <h2 id="feature-tracks-heading">家族、结构域与位点</h2>
        <span className="sequence-source">选择条目，在序列中高亮对应残基</span>
      </div>
      <div className="feature-scale" aria-label="序列坐标范围">
        <span className="feature-axis"><span>1</span><span>{result.sequence_length} aa</span></span>
      </div>
      {grouped.map(({ label, items }) => (
        <div className="feature-group" key={label}>
          <h3>{label}</h3>
          {items.length ? (
            <ul className="feature-list">
              {items.map((feature) => <FeatureTrack key={feature.id} feature={feature}
                length={result.sequence_length} selected={selectedId === feature.id} onSelect={onSelect} />)}
            </ul>
          ) : <p className="muted state-message">暂无该类注释。</p>}
        </div>
      ))}
    </section>
  );
}

function FeatureTrack({ feature, length, selected, onSelect }: {
  feature: FeatureAnnotation;
  length: number;
  selected: boolean;
  onSelect: (id: string) => void;
}) {
  return (
    <li className="feature-row">
      <button className="feature-track" type="button" aria-pressed={selected}
        disabled={!feature.ranges.length} onClick={() => onSelect(feature.id)}>
        <span className="feature-label">
          <strong>{feature.name}</strong>
          <small>{featureTitle(feature.kind)} · {feature.source}{feature.source === "InterPro" && ` · ${feature.id}`}</small>
        </span>
        <span className="feature-rail" aria-hidden="true" data-source={feature.source}>
          {feature.ranges.map(({ start, end }) => (
            <span key={`${start}-${end}`} style={{
              left: `${(start - 1) / length * 100}%`,
              width: `${(end - start + 1) / length * 100}%`,
            }} />
          ))}
        </span>
        <span className="feature-coordinates">
          {feature.ranges.length ? feature.ranges.map(formatPosition).join("、") : "无可映射区段"}
        </span>
      </button>
      {selected && feature.evidence.length > 0 && <EvidenceList evidence={feature.evidence} />}
    </li>
  );
}

function GoResults({ terms }: { terms: GoAnnotation[] }) {
  const grouped = goAspects.map((aspect) => ({
    ...aspect, terms: terms.filter((term) => term.aspect === aspect.id),
  }));
  return (
    <section className="panel dashboard-card" aria-labelledby="go-results-heading">
      <div className="sequence-section-heading">
        <h2 id="go-results-heading">GO 功能分类</h2>
        <span className="sequence-source">UniProtKB · 按唯一 GO ID 计数</span>
      </div>
      <div className="go-summary">
        {grouped.map(({ id, label, color, terms: items }) => (
          <div className="go-summary-row" key={id}>
            <span>{label}</span>
            <span className="go-bar" aria-hidden="true">
              <span style={{ background: color, width: `${terms.length ? items.length / terms.length * 100 : 0}%` }} />
            </span>
            <strong>{items.length}</strong>
          </div>
        ))}
      </div>
      {terms.length > 0 && (
        <div className="annotation-scroll" tabIndex={0} role="region" aria-label="GO 注释明细">
          <table className="annotation-table">
            <thead><tr><th scope="col">GO 条目</th><th scope="col">类别</th><th scope="col">证据</th></tr></thead>
            <tbody>
              {grouped.flatMap(({ label, terms: items }) => items.map((item) => (
                <tr key={item.id}>
                  <td>
                    <a className="annotation-link" target="_blank" rel="noreferrer"
                      href={`https://amigo.geneontology.org/amigo/term/${encodeURIComponent(item.id)}`}>
                      {item.id}<ArrowUpRight size={13} aria-hidden="true" />
                    </a>
                    <span className="go-term">{item.term}</span>
                  </td>
                  <td>{label}</td>
                  <td>
                    {item.assignments.length ? <span>{item.assignments.join("、")}</span> : null}
                    <EvidenceList evidence={item.evidence} />
                    {!item.assignments.length && !item.evidence.length && <span className="muted">未列出</span>}
                  </td>
                </tr>
              )))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function EvidenceList({ evidence }: { evidence: AnnotationEvidence[] }) {
  if (!evidence.length) return null;
  return (
    <ul className="annotation-evidence" aria-label="数据库证据">
      {evidence.map(({ code, source, reference }) => (
        <li key={`${code}-${source}-${reference}`}>{[code, source, reference].filter(Boolean).join(" · ")}</li>
      ))}
    </ul>
  );
}

function RelatedDatabases({ references }: { references: FunctionalAnnotation["references"] }) {
  const groups = new Map<string, FunctionalAnnotation["references"]>();
  for (const reference of references) {
    const group = groups.get(reference.database);
    if (group) group.push(reference);
    else groups.set(reference.database, [reference]);
  }

  return (
    <section className="panel dashboard-card" aria-labelledby="related-databases-heading">
      <h2 id="related-databases-heading">相关数据库</h2>
      {groups.size ? Array.from(groups).sort(([left], [right]) => left.localeCompare(right))
        .map(([database, entries]) => (
          <details className="annotation-reference-group" key={database}>
            <summary><strong>{database}</strong> <span className="muted">{entries.length} 项</span></summary>
            <div className="annotation-reference-scroll" tabIndex={0} role="region" aria-label={`${database} 交叉引用`}>
              <ul className="annotation-references">
                {entries.map(({ id, url, name }) => (
                  <li key={id}>
                    <a href={url} target="_blank" rel="noreferrer">
                      <code>{id}</code><ArrowUpRight size={14} aria-hidden="true" />
                    </a>
                    {name && <span className="muted">{name}</span>}
                  </li>
                ))}
              </ul>
            </div>
          </details>
        )) : <p className="muted">该条目暂无可展示的数据库交叉引用。</p>}
    </section>
  );
}
