import { Activity, ArrowRight, Box, Download, FileUp, Search } from "lucide-react";
import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router";
import { accessionHint } from "../accession";
import { errorMessage } from "../api";
import type { AnalysisTask } from "../api";
import type { MoleculeColor, Representation } from "../components/MoleculeViewer";
import { StructureConfidence } from "../components/StructureConfidence";
import {
  getPrediction, getStructures, queryAlphaFold, residueKey, structureFile, structureSources,
  submitPrediction, uploadStructure,
} from "../structures-api";
import type {
  StructureArtifact, StructureFormat, StructureWorkspace,
} from "../structures-api";
import { taskDestination, useAnalysisTask } from "../task-context";

const MoleculeViewer = lazy(() => import("../components/MoleculeViewer")
  .then(({ MoleculeViewer: Viewer }) => ({ default: Viewer })));

const predictionLabels = {
  queued: "等待运行",
  running: "预测运行中",
  succeeded: "预测已完成",
  failed: "预测失败",
};
const predictionErrors: Record<string, string> = {
  structure_provider_unavailable: "ESM Atlas 暂不可用，可稍后重新提交。",
  structure_bad_response: "ESM Atlas 返回的参考模型数据无法核验。",
  prediction_interrupted: "预测处理已中断，可重新提交。",
};
const formats: Record<StructureFormat, string> = { pdb: "PDB", cif: "mmCIF" };

export default function StructurePage() {
  const { task, taskId, taskError, loadingTask } = useAnalysisTask();
  return (
    <div className="inner-page structure-page">
      <header className="panel page-intro">
        <span className="card-icon" data-color="mint"><Box size={24} aria-hidden="true" /></span>
        <div>
          <h1>三维结构预测与可视化</h1>
          <p>查询、预测或上传模型，交互查看结构、残基与可信度。</p>
        </div>
      </header>
      {loadingTask && <p className="panel dashboard-card state-message" role="status">正在恢复分析任务…</p>}
      {task ? <StructureAnalysis key={task.id} task={task} /> : !loadingTask && (
        <section className="panel dashboard-card">
          <h2>选择结构分析任务</h2>
          {taskError ? <p className="error" role="alert">{taskError}</p>
            : <p className="muted">先创建蛋白质序列任务，再为它添加结构。</p>}
          <Link to={taskDestination("/sequence", taskId)} className="button button-compact">
            前往序列分析 <ArrowRight size={16} aria-hidden="true" />
          </Link>
        </section>
      )}
    </div>
  );
}

function StructureAnalysis({ task }: { task: AnalysisTask }) {
  const [workspace, setWorkspace] = useState<StructureWorkspace | null>(null);
  const [accession, setAccession] = useState(() => accessionHint(task));
  const [selectedId, setSelectedId] = useState("");
  const [busy, setBusy] = useState<"lookup" | "upload" | "predict" | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const job = workspace?.prediction;
  const jobId = job?.id;
  const predicting = job?.status === "queued" || job?.status === "running";
  const structure = workspace?.artifacts.find(({ id }) => id === selectedId) ?? workspace?.artifacts[0];

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void getStructures(task.id, signal).then(
      (result) => {
        if (signal.aborted) return;
        setWorkspace(result);
        if (result.verified_accession) setAccession((previous) => previous || result.verified_accession || "");
      },
      (failure: unknown) => { if (!signal.aborted) setError(errorMessage(failure)); },
    );
    return () => controller.abort();
  }, [task.id, attempt]);

  useEffect(() => {
    if (!jobId || !predicting) return;
    const controller = new AbortController();
    const { signal } = controller;
    let timer: number;

    async function poll(id: string) {
      try {
        const current = await getPrediction(task.id, id, signal);
        if (signal.aborted) return;
        if (current.status === "succeeded") {
          const updated = await getStructures(task.id, signal);
          if (signal.aborted) return;
          setWorkspace(updated);
          setSelectedId(current.artifact_id ?? "");
          return;
        }
        setWorkspace((previous) => previous && { ...previous, prediction: current });
        if (current.status === "queued" || current.status === "running") {
          timer = window.setTimeout(() => void poll(id), 1000);
        }
      } catch (failure) {
        if (!signal.aborted) {
          setError(errorMessage(failure));
          timer = window.setTimeout(() => void poll(id), 2500);
        }
      }
    }

    timer = window.setTimeout(() => void poll(jobId), 850);
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [jobId, predicting, task.id]);

  function addArtifact(artifact: StructureArtifact) {
    setWorkspace((previous) => previous && { ...previous, artifacts: [artifact, ...previous.artifacts] });
    setSelectedId(artifact.id);
  }

  async function lookup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy("lookup");
    setError("");
    try { addArtifact(await queryAlphaFold(task.id, accession.trim())); }
    catch (failure) { setError(errorMessage(failure)); }
    finally { setBusy(null); }
  }

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const file = new FormData(form).get("structure");
    if (!(file instanceof File) || !file.size) {
      setError("请选择一个非空结构文件。");
      return;
    }
    setBusy("upload");
    setError("");
    try {
      addArtifact(await uploadStructure(task.id, file));
      form.reset();
    } catch (failure) { setError(errorMessage(failure)); }
    finally { setBusy(null); }
  }

  async function predict() {
    setBusy("predict");
    setError("");
    try {
      const prediction = await submitPrediction(task.id);
      setWorkspace((previous) => previous && { ...previous, prediction });
      if (prediction.artifact_id) setSelectedId(prediction.artifact_id);
    } catch (failure) { setError(errorMessage(failure)); }
    finally { setBusy(null); }
  }

  if (!workspace) {
    return <section className="panel dashboard-card">
      {error ? <>
        <p className="error" role="alert">{error}</p>
        <button className="button button-compact" onClick={() => { setError(""); setAttempt((value) => value + 1); }}>
          重试载入
        </button>
      </> : <p role="status" className="muted">正在载入结构记录…</p>}
    </section>;
  }

  return (
    <>
      <section className="panel dashboard-card" aria-labelledby="structure-input-heading">
        <div className="sequence-section-heading">
          <h2 id="structure-input-heading">获取结构</h2>
          <span className="sequence-source">{task.name ?? "未命名任务"} · {task.sequence.length} aa</span>
        </div>
        <div className="structure-inputs">
          <form className="task-form structure-action" onSubmit={lookup}>
            <h3>AlphaFold DB</h3>
            <label>UniProtKB accession
              <input required value={accession} maxLength={40} autoComplete="off"
                placeholder="例如 P69905" onChange={(event) => setAccession(event.target.value)} />
            </label>
            <button className="button button-compact" disabled={busy !== null}>
              <Search size={15} aria-hidden="true" />{busy === "lookup" ? "正在查询…" : "查询已有结构"}
            </button>
          </form>
          <form className="task-form structure-action" onSubmit={upload}>
            <h3>上传结构</h3>
            <label>结构文件
              <input type="file" name="structure" required accept=".pdb,.cif,.mmcif" />
            </label>
            <button className="button button-compact" disabled={busy !== null}>
              <FileUp size={15} aria-hidden="true" />{busy === "upload" ? "正在上传…" : "上传并查看"}
            </button>
          </form>
          <div className="structure-action">
            <h3>ESMFold v1 实时预测</h3>
            <p className="muted state-message">
              适用于 <a className="annotation-link" href="https://www.uniprot.org/uniprotkb/P69905/entry"
                target="_blank" rel="noreferrer">P69905</a> 人血红蛋白 α 链公开参考序列。
            </p>
            <button type="button" className="button button-compact"
              disabled={!workspace.reference_prediction_available || predicting || busy !== null}
              onClick={() => void predict()}>
              <Activity size={15} aria-hidden="true" />提交参考预测
            </button>
            {job && <p className={job.status === "failed" ? "error state-message" : "state-message"} role="status">
              {predictionLabels[job.status]}
              {job.error && ` · ${predictionErrors[job.error] ?? "当前任务未得到结构文件。"}`}
            </p>}
          </div>
        </div>
        {error && <p className="error state-message" role="alert">{error}</p>}
      </section>

      {structure ? (
        <>
          <section className="panel dashboard-card structure-selector" aria-labelledby="saved-structures-heading">
            <h2 id="saved-structures-heading">已保存结构</h2>
            <label>当前模型
              <select value={structure.id} onChange={(event) => setSelectedId(event.target.value)}>
                {workspace.artifacts.map((item) => <option key={item.id} value={item.id}>
                  {structureSources[item.source]} · {item.label}
                </option>)}
              </select>
            </label>
          </section>
          <StructureModel key={structure.id} artifact={structure} />
          <StructureConfidence key={`confidence-${structure.id}`} artifact={structure} />
        </>
      ) : <p className="panel dashboard-card muted">当前任务尚无结构。查询、上传或预测后可在这里查看。</p>}
    </>
  );
}

function StructureModel({ artifact }: { artifact: StructureArtifact }) {
  const [format, setFormat] = useState(artifact.formats[0]);
  const [representation, setRepresentation] = useState<Representation>("cartoon");
  const [color, setColor] = useState<MoleculeColor>(artifact.confidence_source ? "plddt" : "amino");
  const [selected, setSelected] = useState("");
  const scores = useMemo(() => new Map(artifact.residues.flatMap((residue) => residue.plddt === null
    ? [] : [[residueKey(residue), residue.plddt] as const])), [artifact.residues]);
  const residue = artifact.residues.find((item) => residueKey(item) === selected);

  return (
    <section className="panel dashboard-card" aria-labelledby="molecule-heading">
      <div className="sequence-section-heading">
        <h2 id="molecule-heading">三维结构</h2>
        <span className="sequence-source">
          {structureSources[artifact.source]}{artifact.version !== null && ` · v${artifact.version}`}
        </span>
      </div>
      <div className="structure-view-grid">
        <div className="structure-view-main">
          <div className="structure-controls">
            <label>表示方式
              <select value={representation} onChange={(event) => setRepresentation(event.target.value as Representation)}>
                <option value="cartoon">Cartoon</option><option value="surface">Surface</option>
                <option value="stick">Stick</option><option value="sphere">Sphere</option>
              </select>
            </label>
            <label>着色
              <select value={color} onChange={(event) => setColor(event.target.value as MoleculeColor)}>
                <option value="amino">氨基酸类型</option><option value="chain">结构链</option>
                <option value="ssPyMol">二级结构</option>
                {scores.size > 0 && <option value="plddt">pLDDT</option>}
              </select>
            </label>
            <label>加载格式
              <select value={format} onChange={(event) => setFormat(event.target.value as StructureFormat)}>
                {artifact.formats.map((item) => <option value={item} key={item}>{formats[item]}</option>)}
              </select>
            </label>
          </div>
          <Suspense fallback={<div className="molecule-frame"><p role="status" className="molecule-overlay">载入 WebGL 查看器…</p></div>}>
            <MoleculeViewer key={format} file={structureFile(artifact, format)} format={format}
              representation={representation} color={color} confidence={scores} selected={selected} onSelect={setSelected} />
          </Suspense>
          <p className="sequence-source">左键拖动旋转 · 滚轮缩放 · 中键拖动平移 · 点击残基查看详情</p>
        </div>
        <aside className="structure-inspector">
          <h3>模型详情</h3>
          <p>{artifact.label}</p>
          <p className="muted state-message">{artifact.chain_count} 条链 · {artifact.residues.length} 个残基 · {artifact.atom_count} 个原子</p>
          <label>选择残基
            <select value={residue ? selected : ""} onChange={(event) => setSelected(event.target.value)}>
              <option value="">未选择</option>
              {artifact.residues.map((item) => {
                const id = residueKey(item);
                return <option value={id} key={id}>{item.chain || "无链名"} · {item.name} {item.number}{item.insertion_code}</option>;
              })}
            </select>
          </label>
          {residue && <dl className="task-details residue-details" aria-live="polite">
            <dt>残基</dt><dd>{residue.name} {residue.number}{residue.insertion_code}</dd>
            <dt>结构链</dt><dd>{residue.chain || "无链名"}</dd>
            {residue.task_position !== null && <><dt>序列位置</dt><dd>{residue.task_position}</dd></>}
            {residue.plddt !== null && <><dt>pLDDT</dt><dd>{residue.plddt.toFixed(2)}</dd></>}
          </dl>}
          <div className="structure-downloads">
            {artifact.formats.map((item) => <a href={structureFile(artifact, item)} download
              className="button button-compact button-outline" key={item}>
              <Download size={15} aria-hidden="true" /> 下载 {formats[item]}
            </a>)}
          </div>
        </aside>
      </div>
    </section>
  );
}
