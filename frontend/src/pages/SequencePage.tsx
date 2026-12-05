import { Fingerprint, Plus, RotateCcw } from "lucide-react";
import { useEffect, useState } from "react";
import { runSequenceAnalysis, errorMessage } from "../api";
import type { AnalysisTask, SequenceAnalysis } from "../api";
import { SequenceResults } from "../components/SequenceResults";
import { SequenceViewer } from "../components/SequenceViewer";
import { TaskForm } from "../components/TaskForm";
import { useAnalysisTask } from "../task-context";

export default function SequencePage() {
  const { task, loadingTask, taskError } = useAnalysisTask();
  const [showInput, setShowInput] = useState(false);
  const inputVisible = showInput || (!task && !loadingTask);

  return (
    <div className="inner-page sequence-page">
      <header className="panel page-intro sequence-intro">
        <span className="card-icon"><Fingerprint size={24} aria-hidden="true" /></span>
        <div className="sequence-intro-text">
          <h1>蛋白质序列分析</h1>
          <p>查看标准氨基酸的组成、比例和序列的理论理化性质。</p>
        </div>
        {task && (
          <button type="button" className="button button-outline"
            aria-expanded={inputVisible} aria-controls="sequence-input"
            onClick={() => setShowInput(!showInput)}>
            <Plus size={16} aria-hidden="true" />
            {showInput ? "收起输入" : "更换序列"}
          </button>
        )}
      </header>

      {taskError && <p className="panel dashboard-card error" role="alert">{taskError}</p>}
      {loadingTask && <p className="panel dashboard-card state-message" role="status">正在恢复分析任务…</p>}
      <div id="sequence-input" hidden={!inputVisible}>
        {inputVisible && <TaskForm allowFasta onCreated={() => setShowInput(false)} />}
      </div>
      {task && <CurrentSequence key={task.id} task={task} />}
    </div>
  );
}

function CurrentSequence({ task }: { task: AnalysisTask }) {
  return (
    <>
      <section className="panel dashboard-card sequence-task" aria-labelledby="sequence-task-heading">
        <div>
          <h2 id="sequence-task-heading">当前分析任务</h2>
          <strong>{task.name ?? "未命名任务"}</strong>
        </div>
        <dl className="task-details">
          <dt>任务 ID</dt>
          <dd><code>{task.id}</code></dd>
          {task.fasta_id && <><dt>FASTA ID</dt><dd><code>{task.fasta_id}</code></dd></>}
          {task.fasta_header && <><dt>FASTA 标题</dt><dd>{task.fasta_header}</dd></>}
        </dl>
      </section>
      <AnalysisDetails taskId={task.id} />
      <SequenceViewer sequence={task.sequence} />
    </>
  );
}

type Outcome = { result: SequenceAnalysis } | { error: string } | null;

function AnalysisDetails({ taskId }: { taskId: string }) {
  const [outcome, setOutcome] = useState<Outcome>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void runSequenceAnalysis(taskId, signal).then(
      (result) => { if (!signal.aborted) setOutcome({ result }); },
      (failure: unknown) => { if (!signal.aborted) setOutcome({ error: errorMessage(failure) }); },
    );
    return () => controller.abort();
  }, [taskId, attempt]);

  if (!outcome) return <p className="panel dashboard-card state-message" role="status">正在计算序列指标…</p>;

  if ("error" in outcome) {
    return (
      <div className="panel dashboard-card">
        <p className="error" role="alert">{outcome.error}</p>
        <button className="button button-compact" type="button" onClick={() => {
          setOutcome(null);
          setAttempt(attempt + 1);
        }}>
          <RotateCcw size={14} aria-hidden="true" /> 重试分析
        </button>
      </div>
    );
  }

  return <SequenceResults result={outcome.result} />;
}
