import { ArrowRight, PanelLeft } from "lucide-react";
import { Link } from "react-router";
import { TaskSummary } from "../components/TaskSummary";
import type { AnalysisModule } from "../modules";
import { taskDestination, useAnalysisTask } from "../task-context";

export function ModulePage({ module }: { module: AnalysisModule }) {
  const { icon: Icon, color, title, description } = module;
  return (
    <div className="inner-page">
      <header className="panel page-intro">
        <span className="card-icon" data-color={color}><Icon size={24} aria-hidden="true" /></span>
        <div>
          <h1>{title}</h1>
          <p>{description}</p>
        </div>
      </header>
      <div className="dashboard-grid">
        <section className="panel dashboard-card" aria-labelledby="module-task-heading">
          <h2 id="module-task-heading">当前分析任务</h2>
          <TaskSummary />
        </section>
        <section className="panel dashboard-card module-readiness" aria-labelledby="readiness-heading">
          <h2 id="readiness-heading">结果</h2>
          <p className="muted">本模块的分析结果将在功能接入后显示。</p>
          <DashboardLink>返回 Dashboard</DashboardLink>
        </section>
      </div>
    </div>
  );
}

export function SettingsPage({ collapsed, toggleSidebar }: {
  collapsed: boolean;
  toggleSidebar: () => void;
}) {
  return (
    <div className="inner-page">
      <h1>设置</h1>
      <section className="panel dashboard-card settings-card" aria-labelledby="navigation-heading">
        <div className="card-heading">
          <span className="card-icon"><PanelLeft size={18} aria-hidden="true" /></span>
          <h2 id="navigation-heading">桌面导航</h2>
        </div>
        <label className="setting-row">
          <span>紧凑侧栏</span>
          <input type="checkbox" checked={collapsed} onChange={toggleSidebar} />
        </label>
      </section>
    </div>
  );
}

export function AboutPage() {
  return (
    <div className="inner-page">
      <h1>关于 ProtInsight</h1>
      <section className="panel dashboard-card about-card" aria-labelledby="about-heading">
        <h2 id="about-heading">蛋白质结构与功能分析平台</h2>
        <p className="muted">
          ProtInsight 将序列分析、功能注释、结构预测与可视化、综合报告、二级结构预测和亚细胞定位组织在同一个任务中。
        </p>
        <p>当前版本提供工作台、序列分析、功能注释和交互式三维结构查看。</p>
      </section>
    </div>
  );
}

export function NotFoundPage() {
  return (
    <div className="inner-page">
      <h1>找不到该页面</h1>
      <div className="panel dashboard-card">
        <DashboardLink>返回 Dashboard</DashboardLink>
      </div>
    </div>
  );
}

function DashboardLink({ children }: { children: string }) {
  const { taskId } = useAnalysisTask();
  return (
    <Link className="button button-compact" to={taskDestination("/", taskId)}>
      {children}<ArrowRight size={15} aria-hidden="true" />
    </Link>
  );
}
