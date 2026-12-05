import { ArrowRight, MapPin, Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router";
import { accessionHint } from "../accession";
import { errorMessage } from "../api";
import type { AnalysisTask } from "../api";
import { LocalizationEvidence, LocalizationScores } from "../components/LocalizationResults";
import { getLocalization, lookupLocalization } from "../localization-api";
import type { LocalizationWorkspace } from "../localization-api";
import { taskDestination, useAnalysisTask } from "../task-context";

const publicReferences = ["Q8N2Z9", "P0CK97"];

function ReferenceLinks() {
  return <div className="localization-reference-links">
    {publicReferences.map((accession) => (
      <a key={accession} href={`https://rest.uniprot.org/uniprotkb/${accession}.fasta`} target="_blank" rel="noreferrer">
        {accession} FASTA
      </a>
    ))}
  </div>;
}

export default function LocalizationPage() {
  const { task, taskId, loadingTask, taskError } = useAnalysisTask();
  return (
    <div className="inner-page localization-page">
      <header className="panel page-intro">
        <span className="card-icon" data-color="mint"><MapPin size={24} aria-hidden="true" /></span>
        <div>
          <h1>蛋白质亚细胞定位预测</h1>
          <p>查看参考序列的细胞区室预测，或按 UniProtKB accession 查阅已收录的定位证据。</p>
        </div>
      </header>
      {loadingTask && <p className="panel dashboard-card state-message" role="status">正在恢复分析任务…</p>}
      {task && <LocalizationPanel key={task.id} task={task} />}
      {!task && !loadingTask && (
        <section className="panel dashboard-card localization-empty">
          <h2>选择要分析的序列</h2>
          {taskError ? <p className="error" role="alert">{taskError}</p> : (
            <p className="muted">在序列分析页创建任务，或导入公开参考 FASTA 体验定位预测。</p>
          )}
          <ReferenceLinks />
          <Link className="button button-compact" to={taskDestination("/sequence", taskId)}>
            前往序列分析 <ArrowRight size={16} aria-hidden="true" />
          </Link>
        </section>
      )}
    </div>
  );
}

function LocalizationPanel({ task }: { task: AnalysisTask }) {
  const [workspace, setWorkspace] = useState<LocalizationWorkspace | null>(null);
  const [accession, setAccession] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [error, setError] = useState("");
  const [querying, setQuerying] = useState(false);
  const requestLifetime = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    requestLifetime.current = controller;
    void getLocalization(task.id, signal).then(
      (result) => {
        if (signal.aborted) return;
        setWorkspace(result);
        setAccession(result.annotation?.requested_accession || result.suggested_accession
          || result.reference_accession || accessionHint(task));
      },
      (failure: unknown) => { if (!signal.aborted) setError(errorMessage(failure)); },
    );
    return () => controller.abort();
  }, [attempt, task]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const signal = requestLifetime.current?.signal;
    if (!signal || signal.aborted || querying) return;
    setError("");
    setQuerying(true);
    try {
      const annotation = await lookupLocalization(task.id, accession.trim(), signal);
      if (!signal.aborted) setWorkspace((current) => current && { ...current, annotation });
    } catch (failure) {
      if (!signal.aborted) setError(errorMessage(failure));
    } finally {
      if (!signal.aborted) setQuerying(false);
    }
  }

  if (!workspace) return <section className="panel dashboard-card localization-empty">
    {error ? <><p className="error" role="alert">{error}</p><button className="button button-compact" onClick={() => {
      setError("");
      setAttempt(attempt + 1);
    }}>重新加载</button></> : <p role="status" className="muted">正在恢复定位结果…</p>}
  </section>;

  return (
    <>
      <section className="panel dashboard-card localization-query" aria-labelledby="localization-query-title">
        <div className="sequence-section-heading">
          <h2 id="localization-query-title">查询 UniProtKB 定位注释</h2>
          <span className="sequence-source annotation-task-name">
            {task.name || task.accession || task.fasta_id || "当前任务"} · {task.sequence.length} aa
          </span>
        </div>
        <form className="task-form annotation-form" onSubmit={submit}>
          <label htmlFor="localization-accession">UniProtKB accession
            <input id="localization-accession" value={accession} required maxLength={10} autoComplete="off"
              spellCheck={false} aria-describedby="localization-query-help" onChange={(event) => setAccession(event.target.value)} />
          </label>
          <button type="submit" className="button button-compact" disabled={!accession.trim() || querying}>
            <Search size={16} aria-hidden="true" /> {querying ? "正在查询…" : "查询定位注释"}
          </button>
          <p id="localization-query-help" className="muted">核对任务序列与 UniProtKB 参考序列完全一致后保存证据。</p>
        </form>
        {querying && <p className="muted" role="status">正在核对序列和读取数据库记录…</p>}
        {error && <p className="error" role="alert">{error}</p>}
      </section>
      <div className="localization-columns">
        {workspace.prediction ? <LocalizationScores prediction={workspace.prediction} /> : (
          <section className="panel dashboard-card localization-empty">
            <h2>模型预测</h2>
            <p className="muted">{workspace.reference_accession
              ? `${workspace.reference_accession} 的参考预测暂不可用。`
              : "当前序列没有可用的模型预测。DeepLoc 2.1 适用于真核蛋白，本项目提供以下公开参考序列的预计算结果。"}
            </p>
            <ReferenceLinks />
          </section>
        )}
        <LocalizationEvidence annotation={workspace.annotation} />
      </div>
    </>
  );
}
