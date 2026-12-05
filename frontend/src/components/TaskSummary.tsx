import { FlaskConical } from "lucide-react";
import { useAnalysisTask } from "../task-context";

export function TaskSummary() {
  const { task, loadingTask, taskError } = useAnalysisTask();

  if (loadingTask) return <p className="state-message" role="status">正在恢复分析任务…</p>;
  if (taskError) return <p className="state-message error" role="alert">{taskError}</p>;

  if (!task) {
    return (
      <div className="empty-task">
        <span className="empty-task-icon"><FlaskConical size={23} aria-hidden="true" /></span>
        <strong>尚无当前任务</strong>
        <p>创建任务后，各分析页面会共享这条序列。</p>
      </div>
    );
  }

  return (
    <div className="task-summary">
      <div className="task-summary-name">
        <span className="card-icon"><FlaskConical size={19} aria-hidden="true" /></span>
        <strong>{task.name ?? "未命名任务"}</strong>
      </div>
      <dl className="task-details">
        <dt>序列长度</dt>
        <dd>{task.sequence.length} aa</dd>
        {task.accession && <><dt>UniProt</dt><dd><code>{task.accession}</code></dd></>}
        <dt>任务 ID</dt>
        <dd><code>{task.id}</code></dd>
      </dl>
    </div>
  );
}
