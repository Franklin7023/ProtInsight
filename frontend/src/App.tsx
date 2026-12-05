import { lazy, Suspense, useState } from "react";
import { BrowserRouter, Route, Routes } from "react-router";
import { WorkspaceLayout } from "./components/WorkspaceLayout";
import { modules } from "./modules";
import { Dashboard } from "./pages/Dashboard";
import { AboutPage, ModulePage, NotFoundPage, SettingsPage } from "./pages/WorkspacePages";
import { TaskProvider } from "./task-context";

const sidebarPreference = "protinsight.sidebar-collapsed";
const SequencePage = lazy(() => import("./pages/SequencePage"));
const AnnotationPage = lazy(() => import("./pages/AnnotationPage"));
const StructurePage = lazy(() => import("./pages/StructurePage"));
const SecondaryStructurePage = lazy(() => import("./pages/SecondaryStructurePage"));
const LocalizationPage = lazy(() => import("./pages/LocalizationPage"));
const ReportPage = lazy(() => import("./pages/ReportPage"));
const implementedPages = {
  "/sequence": SequencePage,
  "/annotation": AnnotationPage,
  "/structure": StructurePage,
  "/secondary-structure": SecondaryStructurePage,
  "/localization": LocalizationPage,
  "/report": ReportPage,
};

export function App() {
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return window.localStorage.getItem(sidebarPreference) === "true";
    } catch {
      return false;
    }
  });

  function toggleSidebar() {
    const next = !collapsed;
    setCollapsed(next);
    try {
      window.localStorage.setItem(sidebarPreference, String(next));
    } catch {
      // The preference still applies for this session when storage is unavailable.
    }
  }

  return (
    <BrowserRouter>
      <TaskProvider>
        <Routes>
          <Route element={<WorkspaceLayout collapsed={collapsed} toggleSidebar={toggleSidebar} />}>
            <Route index element={<Dashboard />} />
            {modules.map((module) => {
              const Page = implementedPages[module.path as keyof typeof implementedPages];
              return (
                <Route key={module.path} path={module.path} element={Page
                  ? <Suspense fallback={<p role="status">正在打开分析页面…</p>}><Page /></Suspense>
                  : <ModulePage module={module} />} />
              );
            })}
            <Route path="/settings" element={<SettingsPage collapsed={collapsed} toggleSidebar={toggleSidebar} />} />
            <Route path="/about" element={<AboutPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </TaskProvider>
    </BrowserRouter>
  );
}
