import { createContext, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { useLocation, useNavigate } from "react-router";
import { checkHealth, createTask, errorMessage, getTask } from "./api";
import type { AnalysisTask } from "./api";

type Connection = "checking" | "available" | "unavailable";
type TaskResolution =
  | { id: string; task: AnalysisTask }
  | { id: string; error: string };

interface TaskContextValue {
  taskId: string | null;
  task: AnalysisTask | null;
  loadingTask: boolean;
  taskError: string | null;
  connection: Connection;
  createAnalysisTask: (data: Parameters<typeof createTask>[0]) => Promise<void>;
}

const TaskContext = createContext<TaskContextValue | null>(null);

export function TaskProvider({ children }: { children: ReactNode }) {
  const { search } = useLocation();
  const navigate = useNavigate();
  const taskId = new URLSearchParams(search).get("task") || null;
  const [resolution, setResolution] = useState<TaskResolution | null>(null);
  const [connection, setConnection] = useState<Connection>("checking");
  const activeResolution = resolution?.id === taskId ? resolution : null;
  const loadingTask = taskId !== null && activeResolution === null;

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void checkHealth(signal).then(
      () => { if (!signal.aborted) setConnection("available"); },
      () => { if (!signal.aborted) setConnection("unavailable"); },
    );
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!taskId || !loadingTask) return;

    const controller = new AbortController();
    const { signal } = controller;
    void getTask(taskId, signal).then(
      (task) => {
        if (signal.aborted) return;
        setResolution({ id: taskId, task });
        setConnection("available");
      },
      (failure: unknown) => {
        if (signal.aborted) return;
        setResolution({ id: taskId, error: errorMessage(failure) });
      },
    );
    return () => controller.abort();
  }, [taskId, loadingTask]);

  async function createAnalysisTask(data: Parameters<typeof createTask>[0]) {
    const task = await createTask(data);
    const url = new URL(window.location.href);
    url.searchParams.set("task", task.id);
    setResolution({ id: task.id, task });
    setConnection("available");
    void navigate(`${url.pathname}${url.search}${url.hash}`, { replace: true });
  }

  return (
    <TaskContext.Provider value={{
      taskId,
      task: activeResolution && "task" in activeResolution ? activeResolution.task : null,
      taskError: activeResolution && "error" in activeResolution ? activeResolution.error : null,
      loadingTask,
      connection,
      createAnalysisTask,
    }}>
      {children}
    </TaskContext.Provider>
  );
}

export function useAnalysisTask() {
  const context = useContext(TaskContext);
  if (!context) throw new Error("TaskProvider is required.");
  return context;
}

export function taskDestination(path: string, taskId: string | null) {
  return {
    pathname: path,
    search: taskId ? `?${new URLSearchParams({ task: taskId })}` : "",
  };
}
