import { ArrowRight, Braces, FileUp, Type } from "lucide-react";
import { useRef, useState } from "react";
import type { FormEvent, Ref } from "react";
import { errorMessage } from "../api";
import { useAnalysisTask } from "../task-context";

interface TaskFormProps {
  sequenceRef?: Ref<HTMLTextAreaElement>;
  allowFasta?: boolean;
  onCreated?: () => void;
}

export function TaskForm({ sequenceRef, allowFasta = false, onCreated }: TaskFormProps) {
  const { createAnalysisTask } = useAnalysisTask();
  const [mode, setMode] = useState<"text" | "file">("text");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const inFlight = useRef(false);
  const importing = allowFasta && mode === "file";

  async function submitTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;
    const fields = new FormData(event.currentTarget);
    const name = String(fields.get("name") ?? "").trim() || null;
    const file = fields.get("fasta");
    if (importing && !(file instanceof File && file.size > 0)) {
      setError("请选择一个非空 FASTA 文件。");
      return;
    }

    inFlight.current = true;
    setError("");
    setSubmitting(true);

    try {
      await createAnalysisTask(importing && file instanceof File
        ? { name, file }
        : { name, sequence: String(fields.get("sequence") ?? "") });
      onCreated?.();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      inFlight.current = false;
      setSubmitting(false);
    }
  }

  return (
    <section className="panel dashboard-card" aria-labelledby="create-heading">
      <div className="card-heading">
        <span className="card-icon"><Braces size={18} aria-hidden="true" /></span>
        <h2 id="create-heading">创建分析任务</h2>
      </div>
      <form className="task-form" onSubmit={submitTask}>
        {allowFasta && (
          <div className="sequence-input-switch" role="group" aria-label="序列输入方式">
            <button type="button" aria-pressed={!importing} disabled={submitting}
              onClick={() => { setMode("text"); setError(""); }}>
              <Type size={16} aria-hidden="true" /> 文本输入
            </button>
            <button type="button" aria-pressed={importing} disabled={submitting}
              onClick={() => { setMode("file"); setError(""); }}>
              <FileUp size={16} aria-hidden="true" /> 上传 FASTA
            </button>
          </div>
        )}
        <label>
          <span>任务名称 <span className="muted">（选填）</span></span>
          <input name="name" maxLength={160} autoComplete="off" />
        </label>
        <label hidden={importing}>
          蛋白质序列
          <textarea
            ref={sequenceRef}
            name="sequence"
            rows={3}
            required={!importing}
            disabled={importing}
            spellCheck={false}
            aria-describedby="sequence-help"
          />
        </label>
        {allowFasta && (
          <label hidden={!importing}>
            FASTA 文件
            <input name="fasta" type="file" accept=".fasta,.fa,.faa,.fas,.fsa,.txt"
              required={importing} disabled={!importing} aria-describedby="sequence-help" />
          </label>
        )}
        <div className="form-footer">
          <p id="sequence-help" className="muted">
            {importing ? "每次上传 1 条记录，文件最大 1 MiB。" : "支持 20 种标准氨基酸，自动忽略空白。"}
          </p>
          <button className="button button-compact" disabled={submitting}>
            {submitting ? "正在创建…" : allowFasta ? "创建并分析" : "创建任务"}
            <ArrowRight size={15} aria-hidden="true" />
          </button>
        </div>
      </form>
      {error && <p className="state-message error" role="alert">{error}</p>}
    </section>
  );
}
