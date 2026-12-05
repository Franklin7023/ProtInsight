import {
  Atom, ChevronRight, FlaskConical, Info, LayoutDashboard, Menu,
  PanelLeftClose, PanelLeftOpen, Settings2, X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { modules } from "../modules";
import { taskDestination, useAnalysisTask } from "../task-context";

const utilityLinks = [
  { path: "/settings", title: "设置", icon: Settings2 },
  { path: "/about", title: "关于", icon: Info },
];

const dashboard = { path: "/", title: "Dashboard", icon: LayoutDashboard };

const connectionLabels = {
  checking: "检查 API",
  available: "API 已连接",
  unavailable: "API 暂不可用",
};

interface LayoutProps {
  collapsed: boolean;
  toggleSidebar: () => void;
}

export function WorkspaceLayout({ collapsed, toggleSidebar }: LayoutProps) {
  const { pathname } = useLocation();
  const { connection } = useAnalysisTask();
  const drawerRef = useRef<HTMLDialogElement>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const CollapseIcon = collapsed ? PanelLeftOpen : PanelLeftClose;
  const collapseLabel = collapsed ? "展开侧栏" : "收起侧栏";
  const pageTitle = pathname === "/" ? dashboard.title
    : modules.find((item) => item.path === pathname)?.title
      ?? utilityLinks.find((item) => item.path === pathname)?.title ?? "页面未找到";

  useEffect(() => {
    document.title = `${pageTitle} | ProtInsight`;
  }, [pageTitle]);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  useEffect(() => {
    const desktop = window.matchMedia("(min-width: 800px)");
    function closeOnDesktop(event: MediaQueryListEvent) {
      if (event.matches) drawerRef.current?.close();
    }
    desktop.addEventListener("change", closeOnDesktop);
    return () => desktop.removeEventListener("change", closeOnDesktop);
  }, []);

  function openDrawer() {
    drawerRef.current?.showModal();
    setDrawerOpen(true);
  }

  return (
    <div className="app-shell" data-collapsed={collapsed}>
      <a className="skip-link" href="#main-content">跳到主内容</a>
      <aside className="desktop-sidebar" aria-label="侧栏">
        <SidebarContent
          compact={collapsed}
          toggle={(
            <button className="icon-button collapse-button" type="button"
              aria-label={collapseLabel} title={collapseLabel} onClick={toggleSidebar}>
              <CollapseIcon size={18} aria-hidden="true" />
            </button>
          )}
        />
      </aside>

      <dialog
        className="mobile-drawer"
        id="mobile-navigation"
        ref={drawerRef}
        aria-label="侧栏"
        onClose={() => setDrawerOpen(false)}
      >
        <SidebarContent
          compact={false}
          onNavigate={() => drawerRef.current?.close()}
          toggle={(
            <button className="icon-button" type="button" aria-label="关闭导航"
              onClick={() => drawerRef.current?.close()}>
              <X size={20} aria-hidden="true" />
            </button>
          )}
        />
      </dialog>

      <div className="workspace">
        <header className="workspace-header">
          <div className="workspace-trail">
            <button className="icon-button mobile-menu-button" type="button"
              aria-label="打开导航" aria-controls="mobile-navigation"
              aria-expanded={drawerOpen} onClick={openDrawer}>
              <Menu size={21} aria-hidden="true" />
            </button>
            <span className="breadcrumb-prefix">工作台</span>
            <ChevronRight className="breadcrumb-prefix" size={14} aria-hidden="true" />
            <span className="breadcrumb-current">{pageTitle}</span>
          </div>
          <span className="connection" data-state={connection} role="status">
            {connectionLabels[connection]}
          </span>
        </header>

        <main id="main-content" className="page-content" tabIndex={-1}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}

function SidebarContent({ compact, toggle, onNavigate }: {
  compact: boolean;
  toggle: ReactNode;
  onNavigate?: () => void;
}) {
  const { taskId, task, loadingTask, taskError } = useAnalysisTask();
  const summaryLabel = task?.name ?? (task ? "未命名任务" : "尚无任务");
  const summaryDetail = loadingTask ? "正在恢复…" : taskError ? "任务加载失败"
    : task ? `${task.sequence.length} aa` : "在 Dashboard 创建";

  function navItem({ path, title, icon: Icon }: {
    path: string; title: string; icon: typeof LayoutDashboard;
  }) {
    return (
      <NavLink
        className="nav-link"
        key={path}
        to={taskDestination(path, taskId)}
        end
        aria-label={title}
        title={compact ? title : undefined}
        onClick={onNavigate}
      >
        <Icon size={18} aria-hidden="true" />
        <span className="nav-text">{title}</span>
      </NavLink>
    );
  }

  return (
    <div className="sidebar-content">
      <div className="brand-row">
        <Link className="brand" to={taskDestination("/", taskId)} onClick={onNavigate}
          aria-label="ProtInsight 首页" title={compact ? "ProtInsight 首页" : undefined}>
          <span className="brand-icon"><Atom size={23} aria-hidden="true" /></span>
          <span className="brand-name">ProtInsight</span>
        </Link>
        {toggle}
      </div>

      <nav className="sidebar-nav" aria-label="主导航">
        {navItem(dashboard)}
        <div className="nav-group">
          <div className="nav-section-label">分析模块</div>
          {modules.map(navItem)}
        </div>
      </nav>

      <div className="sidebar-footer">
        <div className="sidebar-task">
          <div className="nav-section-label">当前任务</div>
          <Link
            className="sidebar-task-link"
            to={taskDestination("/", taskId)}
            onClick={onNavigate}
            aria-label={`当前任务，${summaryLabel}，${summaryDetail}`}
            title={compact ? `${summaryLabel} · ${summaryDetail}` : undefined}
          >
            <span className="sidebar-task-icon"><FlaskConical size={17} aria-hidden="true" /></span>
            <span className="sidebar-task-text">
              <strong>{loadingTask ? "分析任务" : summaryLabel}</strong>
              <small>{summaryDetail}</small>
            </span>
          </Link>
        </div>
        <nav className="utility-links" aria-label="工作台选项">
          {utilityLinks.map(navItem)}
        </nav>
      </div>
    </div>
  );
}
