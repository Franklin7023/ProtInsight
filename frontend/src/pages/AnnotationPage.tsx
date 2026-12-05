import { ArrowRight, Layers, Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router";
import { accessionHint } from "../accession";
import { errorMessage, getFunctionalAnnotation, queryFunctionalAnnotation } from "../api";
import type { AnalysisTask, FunctionalAnnotation } from "../api";
import { AnnotationResults } from "../components/AnnotationResults";
import { taskDestination, useAnalysisTask } from "../task-context";

export default function AnnotationPage() {
  const { task, taskId, loadingTask, taskError } = useAnalysisTask();
  return (
    <div className="inner-page annotation-page">
      <header className="panel page-intro">
        <span className="card-icon" data-color="blue"><Layers size={24} aria-hidden="true" /></span>
        <div>
          <h1>蛋白质功能注释</h1>
          <p>通过 UniProtKB 和 InterPro 查询家族、结构域、功能位点及 GO 注释。</p>
        </div>
      </header>
      {loadingTask && <p className="panel dashboard-card state-message" role="status">正在恢复分析任务…</p>}
      {task && <AnnotationWorkspace key={task.id} task={task} />}
      {!task && !loadingTask && (
        <section className="panel dashboard-card">
          <h2>选择要注释的序列</h2>
          {taskError ? <p className="error" role="alert">{taskError}</p>
            : <p className="muted">先创建分析任务，再查询与序列匹配的参考记录。</p>}
          <Link className="button button-compact" to={taskDestination("/sequence", taskId)}>
            前往序列分析 <ArrowRight size={16} aria-hidden="true" />
          </Link>
        </section>
      )}
    </div>
  );
}

function AnnotationWorkspace({ task }: { task: AnalysisTask }) {
  const [accession, setAccession] = useState(() => accessionHint(task));
  const [result, setResult] = useState<FunctionalAnnotation | null>(null);
  const [loading, setLoading] = useState(true);
  const [querying, setQuerying] = useState(false);
  const [error, setError] = useState("");
  const inFlight = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void getFunctionalAnnotation(task.id, signal).then(
      (saved) => {
        if (signal.aborted) return;
        setResult(saved);
        if (saved) setAccession(saved.requested_accession);
      },
      (failure: unknown) => { if (!signal.aborted) setError(errorMessage(failure)); },
    ).finally(() => { if (!signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [task.id]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current || loading) return;
    inFlight.current = true;
    setQuerying(true);
    setError("");
    try {
      const found = await queryFunctionalAnnotation(task.id, accession.trim());
      setResult(found);
      setAccession(found.requested_accession);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      inFlight.current = false;
      setQuerying(false);
    }
  }

  return (
    <>
      <section className="panel dashboard-card" aria-labelledby="annotation-search-heading">
        <div className="sequence-section-heading">
          <h2 id="annotation-search-heading">查询参考条目</h2>
          <span className="sequence-source annotation-task-name">
            {task.name ?? "未命名任务"} · {task.sequence.length} aa
          </span>
        </div>
        <form className="task-form annotation-form" onSubmit={submit}>
          <label>
            UniProtKB accession
            <input required autoComplete="off" value={accession} maxLength={40} placeholder="例如 P69905"
              disabled={loading || querying} onChange={(event) => setAccession(event.target.value)}
              aria-describedby="annotation-help" />
          </label>
          <button className="button button-compact" disabled={loading || querying}>
            <Search size={15} aria-hidden="true" />
            {querying ? "正在查询…" : "查询注释"}
          </button>
          <p id="annotation-help" className="muted">
            仅查询公开参考记录。坐标映射要求参考氨基酸序列与当前任务完全一致。
          </p>
        </form>
        {loading && <p className="state-message muted" role="status">正在恢复已保存的注释…</p>}
        {querying && <p className="state-message muted" role="status">正在核对参考序列并获取数据库注释…</p>}
        {error && <p className="state-message error" role="alert">{error}</p>}
      </section>
      {result && <AnnotationResults key={result.retrieved_at} result={result} sequence={task.sequence} />}
    </>
  );
}
