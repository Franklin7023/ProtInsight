import { ArrowDown, ArrowUpRight, FlaskConical, Plus } from "lucide-react";
import { useRef } from "react";
import { Link } from "react-router";
import ribbon from "../assets/protein-ribbon.webp";
import { TaskForm } from "../components/TaskForm";
import { TaskSummary } from "../components/TaskSummary";
import { modules } from "../modules";
import { taskDestination, useAnalysisTask } from "../task-context";

export function Dashboard() {
  const sequenceRef = useRef<HTMLTextAreaElement>(null);
  const { taskId } = useAnalysisTask();

  return (
    <div className="dashboard">
      <section className="hero" aria-labelledby="dashboard-title">
        <img className="hero-art" src={ribbon} alt="" width={1774} height={887} />
        <div className="hero-content">
          <h1 id="dashboard-title">蛋白质分析工作台</h1>
          <p>输入一条氨基酸序列，在六个模块间共享同一分析任务。</p>
          <div className="hero-actions">
            <button className="button" type="button" onClick={() => sequenceRef.current?.focus()}>
              <Plus size={17} aria-hidden="true" />
              新建分析任务
            </button>
            <a className="quiet-link" href="#analysis-modules">
              浏览模块 <ArrowDown size={15} aria-hidden="true" />
            </a>
          </div>
        </div>
        <span className="hero-caption">蛋白结构示意</span>
      </section>

      <div className="dashboard-grid">
        <TaskForm sequenceRef={sequenceRef} />
        <section className="panel dashboard-card" aria-labelledby="current-heading">
          <div className="card-heading">
            <span className="card-icon" data-color="mint">
              <FlaskConical size={18} aria-hidden="true" />
            </span>
            <h2 id="current-heading">当前分析任务</h2>
          </div>
          <TaskSummary />
        </section>
      </div>

      <section className="module-directory" aria-labelledby="analysis-modules">
        <h2 id="analysis-modules">分析模块</h2>
        <div className="module-grid">
          {modules.map(({ path, title, summary, icon: Icon, color }) => (
            <Link className="panel module-card" key={path} to={taskDestination(path, taskId)}>
              <span className="card-icon" data-color={color}><Icon size={21} aria-hidden="true" /></span>
              <span className="module-card-copy">
                <strong>{title}</strong>
                <small>{summary}</small>
              </span>
              <ArrowUpRight className="module-arrow" size={17} aria-hidden="true" />
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
