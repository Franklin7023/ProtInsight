export interface AnalysisTask {
  id: string;
  sequence: string;
  sequence_hash: string;
  name: string | null;
  fasta_header: string | null;
  fasta_id: string | null;
  accession: string | null;
  organism: string | null;
  created_at: string;
}

export interface AminoAcidComposition {
  residue: string;
  count: number;
  percentage: number;
}

export interface SequenceAnalysis {
  task_id: string;
  sequence_hash: string;
  generated_at: string;
  biopython_version: string;
  length: number;
  composition: AminoAcidComposition[];
  molecular_weight_da: number;
  isoelectric_point: number;
  gravy: number;
  instability_index: number;
  aromaticity_percentage: number;
}

export interface ResidueRange {
  start: number;
  end: number;
}

export interface AnnotationEvidence {
  code: string;
  source: string | null;
  reference: string | null;
}

export interface FeatureAnnotation {
  id: string;
  name: string;
  kind: string;
  source: "InterPro" | "UniProtKB";
  ranges: ResidueRange[];
  evidence: AnnotationEvidence[];
}

export interface GoAnnotation {
  id: string;
  term: string;
  aspect: "F" | "P" | "C";
  assignments: string[];
  evidence: AnnotationEvidence[];
}

export interface FunctionalAnnotation {
  task_id: string;
  sequence_hash: string;
  requested_accession: string;
  accession: string;
  protein_name: string;
  organism: string | null;
  entry_type: string | null;
  sequence_length: number;
  retrieved_at: string;
  uniprot_release: string | null;
  uniprot_entry_version: number | null;
  interpro_release: string | null;
  interpro_status: "matched" | "not_found" | "sequence_mismatch";
  features: FeatureAnnotation[];
  go_terms: GoAnnotation[];
  references: { database: string; id: string; name: string | null; url: string }[];
}

export type TaskInput =
  | { name: string | null; sequence: string }
  | { name: string | null; file: File };

const tasksUrl = "/api/v1/tasks";
const validationMessages: Record<string, string> = {
  fasta_encoding: "FASTA 文件必须使用 UTF-8 编码。",
  fasta_header: "FASTA 文件首行必须以 > 开头，并包含序列标识。",
  fasta_identifier: "请输入 FASTA 标题中的序列标识。",
  fasta_multiple_records: "每个任务只接受一条 FASTA 记录。",
  fasta_too_large: "FASTA 文件大小不能超过 1 MiB。",
  invalid_uniprot_accession: "请输入 6 位或 10 位 UniProtKB accession，无需添加异构体编号。",
  uniprot_record_not_found: "UniProtKB 中未找到该 accession。",
  annotation_sequence_mismatch: "当前任务序列与 UniProtKB 参考序列不一致，无法使用该条目的注释。",
  annotation_service_unavailable: "注释数据库暂不可用，请稍后重试。",
  annotation_bad_response: "数据库返回了无法解析的响应，请稍后重试。",
  structure_file_size: "结构文件为空或超过 8 MiB。",
  structure_format: "请选择 PDB 或 mmCIF 文件。",
  structure_parse_error: "文件中没有可读取的蛋白质原子坐标。",
  structure_atom_limit: "首个模型超过 100,000 个原子的显示上限。",
  structure_not_found: "AlphaFold DB 暂无该条目的模型。",
  structure_sequence_mismatch: "AlphaFold DB 的参考序列与当前任务序列不一致。",
  structure_provider_unavailable: "结构服务暂不可用，请稍后重试。",
  structure_bad_response: "结构来源返回了不一致的数据，请稍后重试。",
  structure_reference_only: "实时预测适用于人血红蛋白 α 链 P69905 参考序列。",
  secondary_reference_only: "序列预测结果适用于与人血红蛋白 α 链 P69905 完全一致的任务序列。",
  secondary_reference_unavailable: "S4PRED 参考结果暂不可用。",
  dssp_unavailable: "后端需要可用的 mkdssp 4。配置方法见项目 README。",
  dssp_timeout: "DSSP 处理超过 30 秒，可以重试。",
  dssp_assignment_failed: "DSSP 无法读取此结构的蛋白质主链。请检查坐标文件和 DSSP 配置。",
  dssp_no_assignments: "DSSP 未找到可归类的蛋白质主链残基。",
};

function validationMessage(detail: unknown) {
  if (typeof detail === "string") return detail;
  if (!Array.isArray(detail) || !detail[0]) return undefined;

  const { type, ctx, loc, msg } = detail[0];
  if (type === "invalid_amino_acid") return `第 ${ctx.position} 个残基不是标准氨基酸。`;
  if (type === "sequence_too_long") return `序列最多可包含 ${ctx.limit} 个残基。`;
  if (type === "string_too_short" && loc?.includes("sequence")) return "请输入至少一个氨基酸残基。";
  return validationMessages[type] ?? msg;
}

class ApiError extends Error {
  constructor(readonly status: number, message: string, readonly code?: string) {
    super(message);
  }
}

export async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, options);
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const message = validationMessage(body?.detail);
    const code = Array.isArray(body?.detail) ? body.detail[0]?.type : undefined;
    throw new ApiError(response.status, message ?? `请求失败（HTTP ${response.status}）。`, code);
  }
  return response.json() as Promise<T>;
}

export function checkHealth(signal: AbortSignal) {
  return request<{ status: "ok" }>("/api/health", { signal });
}

export function getTask(id: string, signal: AbortSignal) {
  return request<AnalysisTask>(`${tasksUrl}/${encodeURIComponent(id)}`, { signal });
}

export function createTask(data: TaskInput) {
  if ("file" in data) {
    const form = new FormData();
    form.append("file", data.file);
    if (data.name) form.append("name", data.name);
    return request<AnalysisTask>(`${tasksUrl}/fasta`, { method: "POST", body: form });
  }

  return request<AnalysisTask>(tasksUrl, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function runSequenceAnalysis(id: string, signal: AbortSignal) {
  return request<SequenceAnalysis>(`${tasksUrl}/${encodeURIComponent(id)}/sequence-analysis`, {
    method: "POST",
    signal,
  });
}

export function getFunctionalAnnotation(id: string, signal: AbortSignal) {
  return request<FunctionalAnnotation | null>(`${tasksUrl}/${encodeURIComponent(id)}/functional-annotation`, { signal });
}

export function queryFunctionalAnnotation(id: string, accession: string) {
  return request<FunctionalAnnotation>(`${tasksUrl}/${encodeURIComponent(id)}/functional-annotation`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ accession }),
  });
}

export function errorMessage(failure: unknown): string {
  if (failure instanceof ApiError) {
    if (failure.code && validationMessages[failure.code]) return failure.message;
    if (failure.status === 404) return "找不到该分析任务，请检查任务链接。";
    if (failure.status >= 500) return "API 暂不可用，请稍后重试。";
  }
  if (failure instanceof TypeError) return "连接 API 失败，请检查后端是否已启动。";
  return failure instanceof Error ? failure.message : "请求未完成。";
}
