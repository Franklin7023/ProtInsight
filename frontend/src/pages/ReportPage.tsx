import { ArrowRight, Download, FileText, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { errorMessage } from "../api";
import { ReportResults } from "../components/ReportResults";
import { getReport, reportExport } from "../report-api";
import type { ReportSnapshot } from "../report-api";
import { taskDestination, useAnalysisTask } from "../task-context";

const date = new Intl.DateTimeFormat("zh-CN", { dateStyle: "medium", timeStyle: "short" });

export default function ReportPage() {
  const { task, taskId, loadingTask, taskError } = useAnalysisTask();
  return (
    <div className="inner-page report-page">
      <header className="panel page-intro">
        <span className="card-icon" data-color="blue"><FileText size={24} aria-hidden="true" /></span>
        <div>
          <h1>综合分析报告</h1>
          <p>汇总当前任务的已保存结果、数据库证据和适用的参考预测，导出报告与原始文件。</p>
        </div>
      </header>
      {loadingTask && <p className="panel dashboard-card state-message" role="status">正在恢复分析任务…</p>}
      {task && <ReportWorkspace key={task.id} taskId={task.id} />}
      {!task && !loadingTask && <section className="panel dashboard-card report-empty">
        <h2>选择报告任务</h2>
        {taskError ? <p className="error" role="alert">{taskError}</p> : <p className="muted">先在序列分析页创建任务。</p>}
        <Link className="button button-compact" to={taskDestination("/sequence", taskId)}>
          前往序列分析 <ArrowRight size={16} aria-hidden="true" />
        </Link>
      </section>}
    </div>
  );
}

function ReportWorkspace({ taskId }: { taskId: string }) {
  const [report, setReport] = useState<ReportSnapshot | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void getReport(taskId, signal).then(
      (data) => { if (!signal.aborted) setReport(data); },
      (failure: unknown) => { if (!signal.aborted) setError(errorMessage(failure)); },
    ).finally(() => { if (!signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [taskId, attempt]);

  function refresh() {
    setError("");
    setLoading(true);
    setAttempt((current) => current + 1);
  }

  return (
    <>
      <section className="panel dashboard-card report-actions" aria-labelledby="report-export-title">
        <div className="sequence-section-heading">
          <h2 id="report-export-title">报告与文件</h2>
          {report && <span className="sequence-source">汇总时间 {date.format(new Date(report.generated_at))}</span>}
        </div>
        <div className="report-action-list">
          <a className="button button-compact" href={reportExport(taskId, "pdf")} download>
            <Download size={16} aria-hidden="true" /> PDF 报告
          </a>
          <a className="button button-compact button-outline" href={reportExport(taskId, "json")} download>JSON 数据</a>
          <a className="button button-compact button-outline" href={reportExport(taskId, "fasta")} download>FASTA 序列</a>
          <button type="button" className="button button-compact button-outline" disabled={loading} onClick={refresh}>
            <RefreshCw size={15} aria-hidden="true" /> 刷新结果
          </button>
        </div>
        {loading && <p className="muted" role="status">正在汇总任务结果…</p>}
        {error && <p className="error" role="alert">{error}</p>}
      </section>
      {report && <ReportResults report={report} />}
    </>
  );
}
