import { ExternalLink, MapPin } from "lucide-react";
import type { AnnotationEvidence } from "../api";
import type { Compartment, LocalizationAnnotation, LocalizationPrediction, LocationTerm } from "../localization-api";

const compartments: Record<Compartment, string> = {
  nucleus: "细胞核", cytoplasm: "细胞质", cell_membrane: "细胞膜", mitochondrion: "线粒体",
  extracellular: "细胞外", endoplasmic_reticulum: "内质网", plastid: "质体（含叶绿体）",
  golgi: "高尔基体", lysosome_vacuole: "溶酶体 / 液泡", peroxisome: "过氧化物酶体",
};
const membraneTypes: Record<string, string> = {
  Soluble: "可溶性", Transmembrane: "跨膜", Peripheral: "外周膜蛋白", "Lipid-anchored": "脂质锚定",
};
const probability = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const date = new Intl.DateTimeFormat("zh-CN", { dateStyle: "medium" });

export function LocalizationScores({ prediction }: { prediction: LocalizationPrediction }) {
  const scores = [...prediction.scores].sort((left, right) => right.probability - left.probability);
  const reported = scores.filter((row) => row.predicted);
  const primary = reported[0] ?? scores[0];

  return (
    <section className="panel dashboard-card localization-prediction" aria-labelledby="localization-model-title">
      <div className="sequence-section-heading">
        <h2 id="localization-model-title">模型预测</h2>
        <a className="localization-source-link" href={prediction.source_url} target="_blank" rel="noreferrer">
          {prediction.model} <ExternalLink size={13} aria-hidden="true" />
        </a>
      </div>
      <div className="localization-primary">
        <span className="card-icon" data-color="mint"><MapPin size={22} aria-hidden="true" /></span>
        <div>
          <span className="muted">{reported.length ? "主要预测定位" : "最高概率区室"}</span>
          <strong>{compartments[primary.compartment]}</strong>
        </div>
        <span className="localization-primary-probability">{probability.format(primary.probability)}</span>
      </div>
      <dl className="localization-metadata">
        <div><dt>预计算参考</dt><dd>{prediction.accession} · {prediction.protein}</dd></div>
        <div><dt>参考物种</dt><dd>{prediction.organism}</dd></div>
        {prediction.model_mode && <div><dt>模型模式</dt><dd>{prediction.model_mode}</dd></div>}
        {prediction.computed_at && <div><dt>预测日期</dt><dd>{date.format(new Date(prediction.computed_at))}</dd></div>}
        {prediction.source_record && <div><dt>来源记录</dt><dd>{prediction.source_record}</dd></div>}
        {prediction.membrane_types.length > 0 && <div>
          <dt>膜结合类型</dt><dd>{prediction.membrane_types.map((item) => membraneTypes[item] ?? item).join("、")}</dd>
        </div>}
      </dl>
      <div className="localization-ranking">
        <h3>区室预测排名</h3>
        <p className="muted">各区室独立打分。高亮项为模型输出的定位标签。</p>
        <ol className="localization-scores" aria-label="按概率降序排列的十种定位区室">
          {scores.map((row, index) => (
            <li key={row.compartment} data-predicted={row.predicted}>
              <span className="localization-rank" aria-hidden="true">{index + 1}</span>
              <span className="localization-label">{compartments[row.compartment]}
                {row.predicted && <span className="localization-predicted-label">模型标签</span>}
              </span>
              <span className="localization-probability">{probability.format(row.probability)}</span>
              <span className="localization-bar" aria-hidden="true"><i style={{ width: `${row.probability * 100}%` }} /></span>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

export function LocalizationEvidence({ annotation }: { annotation: LocalizationAnnotation | null }) {
  return (
    <section className="panel dashboard-card localization-evidence" aria-labelledby="localization-evidence-title">
      <div className="sequence-section-heading">
        <h2 id="localization-evidence-title">数据库定位证据</h2>
        {annotation && <a className="localization-source-link" target="_blank" rel="noreferrer"
          href={`https://www.uniprot.org/uniprotkb/${encodeURIComponent(annotation.accession)}/entry#subcellular_location`}>
          UniProtKB {annotation.accession} <ExternalLink size={13} aria-hidden="true" />
        </a>}
      </div>
      {!annotation ? <p className="muted">输入匹配的 accession 后，可查看数据库记录的区室、拓扑和文献。</p> : (
        <>
          <p className="localization-record">
            <strong>{annotation.protein}</strong>
            <span className="muted">{[annotation.organism, annotation.uniprot_release,
              annotation.uniprot_entry_version && `条目版本 ${annotation.uniprot_entry_version}`].filter(Boolean).join(" · ")}</span>
          </p>
          {annotation.groups.length === 0 && <p className="muted">该条目暂无专门的亚细胞定位注释。</p>}
          {annotation.groups.map((group, index) => (
            <section className="localization-evidence-group" key={index} aria-label={group.molecule || "定位记录"}>
              {group.molecule && <h3>{group.molecule}</h3>}
              {group.locations.length > 0 && <ul className="localization-entries">
                {group.locations.map(({ location, orientation, topology }, rowIndex) => (
                  <li key={rowIndex}>
                    <LocationLabel term={location} />
                    <LocationQualifier label="拓扑" term={topology} />
                    <LocationQualifier label="朝向" term={orientation} />
                  </li>
                ))}
              </ul>}
              {group.notes.map(({ text, evidence }, noteIndex) => (
                <div key={noteIndex} className="localization-note"><p>{text}</p><Citations evidence={evidence} /></div>
              ))}
            </section>
          ))}
        </>
      )}
    </section>
  );
}

function LocationQualifier({ label, term }: { label: string; term: LocationTerm | null }) {
  return term && <div className="localization-qualifier"><span className="muted">{label}</span><LocationLabel term={term} /></div>;
}

function LocationLabel({ term }: { term: LocationTerm }) {
  return (
    <div className="localization-term">
      <strong>{term.name}</strong>
      {term.id && /^SL-[0-9]+$/.test(term.id) && (
        <a href={`https://www.uniprot.org/locations/${term.id}`} target="_blank" rel="noreferrer">{term.id}</a>
      )}
      <Citations evidence={term.evidence} />
    </div>
  );
}

function Citations({ evidence }: { evidence: AnnotationEvidence[] }) {
  if (!evidence.length) return null;
  return <ul className="annotation-evidence" aria-label="证据代码与文献">
    {evidence.map(({ code, source, reference }, index) => (
      <li key={index}>
        {code}{source === "PubMed" && reference && /^\d+$/.test(reference)
          ? <> · <a href={`https://pubmed.ncbi.nlm.nih.gov/${reference}/`} target="_blank" rel="noreferrer">PubMed {reference}</a></>
          : [source, reference].filter(Boolean).map((item) => ` · ${item}`).join("")}
      </li>
    ))}
  </ul>;
}
