import { Activity, ArrowRight, Box, Fingerprint } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { errorMessage } from "../api";
import type { AnalysisTask } from "../api";
import { SecondaryStructureResults } from "../components/SecondaryStructureResults";
import { getSecondaryResult, getSecondaryWorkspace, runSecondaryAnalysis } from "../secondary-api";
import type { SecondaryResult, SecondaryWorkspace } from "../secondary-api";
import { structureSources } from "../structures-api";
import { taskDestination, useAnalysisTask } from "../task-context";

export default function SecondaryStructurePage() {
  const { task, taskId, loadingTask, taskError } = useAnalysisTask();
  return (
    <div className="inner-page secondary-page">
      <header className="panel page-intro">
        <span className="card-icon" data-color="cyan"><Activity size={24} aria-hidden="true" /></span>
        <div>
          <h1>蛋白质二级结构预测</h1>
          <p>沿氨基酸序列查看螺旋、折叠和卷曲，可读取参考序列预测或从已有三维坐标提取。</p>
        </div>
      </header>
      {loadingTask && <p className="panel dashboard-card state-message" role="status">正在恢复分析任务…</p>}
      {task && <SecondaryWorkspacePanel key={task.id} task={task} />}
      {!task && !loadingTask && (
        <section className="panel dashboard-card">
          <h2>选择要分析的序列</h2>
          {taskError ? <p className="error" role="alert">{taskError}</p>
            : <p className="muted">先在序列分析页新建任务，或导入 P69905 的参考 FASTA 体验序列预测。</p>}
          <Link className="button button-compact" to={taskDestination("/sequence", taskId)}>
            前往序列分析 <ArrowRight size={16} aria-hidden="true" />
          </Link>
        </section>
      )}
    </div>
  );
}

function SecondaryWorkspacePanel({ task }: { task: AnalysisTask }) {
  const [workspace, setWorkspace] = useState<SecondaryWorkspace | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [mode, setMode] = useState<"s4pred" | "dssp" | null>(null);
  const [selected, setSelected] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    void getSecondaryWorkspace(task.id, controller.signal).then(
      (result) => { if (!controller.signal.aborted) setWorkspace(result); },
      (failure: unknown) => { if (!controller.signal.aborted) setError(errorMessage(failure)); },
    );
    return () => controller.abort();
  }, [task.id, attempt]);

  if (!workspace) {
    return (
      <section className="panel dashboard-card" aria-live="polite">
        {error ? <><p className="error">{error}</p><button className="button button-compact" onClick={() => {
          setError("");
          setAttempt(attempt + 1);
        }}>重新加载</button></> : <p className="muted">正在加载二级结构来源…</p>}
      </section>
    );
  }

  const source = mode ?? (workspace.reference_available || !workspace.artifacts.length ? "s4pred" : "dssp");
  const artifact = workspace.artifacts.find(({ id }) => id === selected) ?? workspace.artifacts[0];

  return (
    <>
      <section className="panel dashboard-card secondary-source" aria-labelledby="secondary-source-heading">
        <div className="sequence-section-heading">
          <h2 id="secondary-source-heading">分析来源</h2>
          <span className="sequence-source annotation-task-name">
            {task.name || task.accession || task.fasta_id || "当前任务"} · {task.sequence.length} aa
          </span>
        </div>
        <div className="secondary-source-options" role="group" aria-label="二级结构分析来源">
          <button type="button" aria-pressed={source === "s4pred"} onClick={() => setMode("s4pred")}>
            <Fingerprint size={20} aria-hidden="true" />
            <span><strong>序列预测</strong><small>S4PRED · P69905 公开参考</small></span>
          </button>
          <button type="button" aria-pressed={source === "dssp"} onClick={() => setMode("dssp")}>
            <Box size={20} aria-hidden="true" />
            <span><strong>坐标提取</strong><small>DSSP · 读取任务的三维结构</small></span>
          </button>
        </div>
        {source === "s4pred" && !workspace.reference_available && <p className="muted">
          预计算结果适用于与人血红蛋白 α 链 P69905 完全一致的序列。
          <a href="https://rest.uniprot.org/uniprotkb/P69905.fasta" target="_blank" rel="noreferrer">获取参考 FASTA</a>
        </p>}
        {source === "dssp" && (artifact ? (
          <div className="structure-selector">
            <label htmlFor="secondary-artifact">三维结构</label>
            <select id="secondary-artifact" value={artifact.id} onChange={(event) => setSelected(event.target.value)}>
              {workspace.artifacts.map(({ id, label, source }) => (
                <option key={id} value={id}>{label} · {structureSources[source]}</option>
              ))}
            </select>
          </div>
        ) : (
          <div>
            <p className="muted">当前任务还没有三维结构。可在三维结构页上传 PDB/mmCIF 或查询参考结构。</p>
            <Link className="button button-compact button-outline" to={taskDestination("/structure", task.id)}>
              添加三维结构 <ArrowRight size={16} aria-hidden="true" />
            </Link>
          </div>
        ))}
      </section>
      {source === "s4pred" && workspace.reference_available && (
        <SourceResult key="s4pred" task={task} artifactId={null} dsspVersion={null} />
      )}
      {source === "dssp" && artifact && (
        <SourceResult key={artifact.id} task={task} artifactId={artifact.id} dsspVersion={workspace.dssp_version} />
      )}
    </>
  );
}

function SourceResult({ task, artifactId, dsspVersion }: {
  task: AnalysisTask; artifactId: string | null; dsspVersion: string | null;
}) {
  const [result, setResult] = useState<SecondaryResult | null>(null);
  const [pending, setPending] = useState<"restore" | "run" | null>("restore");
  const [error, setError] = useState("");
  const lifecycle = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    lifecycle.current = controller;
    void getSecondaryResult(task.id, artifactId, signal).then(
      (saved) => { if (!signal.aborted) setResult(saved); },
      (failure: unknown) => { if (!signal.aborted) setError(errorMessage(failure)); },
    ).finally(() => { if (!signal.aborted) setPending(null); });
    return () => controller.abort();
  }, [task.id, artifactId]);

  async function run() {
    const signal = lifecycle.current?.signal;
    if (!signal || signal.aborted) return;
    setError("");
    setPending("run");
    try {
      const analysis = await runSecondaryAnalysis(task.id, artifactId, signal);
      if (!signal.aborted) setResult(analysis);
    } catch (failure) {
      if (!signal.aborted) setError(errorMessage(failure));
    } finally {
      if (!signal.aborted) setPending(null);
    }
  }

  if (result) return <SecondaryStructureResults task={task} result={result} />;
  return (
    <section className="panel dashboard-card secondary-run">
      <h2>{artifactId ? "DSSP 坐标提取" : "S4PRED 序列预测"}</h2>
      <p className="muted">{artifactId
        ? "根据所选结构的首个模型分配二级结构。"
        : "读取人血红蛋白 α 链 P69905 的逐残基预计算预测。"}</p>
      {artifactId && !dsspVersion && <p className="muted">后端需要可用的 mkdssp 4。配置方法见项目 README。</p>}
      <button className="button button-compact" disabled={!!pending || (!!artifactId && !dsspVersion)} onClick={() => void run()}>
        {artifactId ? "运行 DSSP" : "读取预测结果"}
      </button>
      {pending && <p className="state-message muted" role="status">
        {pending === "restore" ? "正在恢复已保存结果…" : artifactId ? "正在分析主链坐标…" : "正在读取参考预测…"}
      </p>}
      {error && <p className="state-message error" role="alert">{error}</p>}
    </section>
  );
}
