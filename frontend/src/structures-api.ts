import { request } from "./api";

export type StructureFormat = "pdb" | "cif";
export type StructureSource = "alphafold_db" | "esmfold" | "upload";

export interface StructureResidue {
  chain: string;
  number: number;
  insertion_code: string;
  name: string;
  task_position: number | null;
  plddt: number | null;
}

export interface StructureArtifact {
  id: string;
  task_id: string;
  source: StructureSource;
  label: string;
  accession: string | null;
  version: number | null;
  created_at: string;
  formats: StructureFormat[];
  chain_count: number;
  atom_count: number;
  residues: StructureResidue[];
  confidence_source: string | null;
  pae_status: "available" | "unavailable" | "too_large";
}

export interface PredictionJob {
  id: string;
  task_id: string;
  status: "queued" | "running" | "succeeded" | "failed";
  created_at: string;
  artifact_id: string | null;
  error: string | null;
}

export interface StructureWorkspace {
  artifacts: StructureArtifact[];
  prediction: PredictionJob | null;
  reference_prediction_available: boolean;
  verified_accession: string | null;
}

export interface PredictedError {
  matrix: number[][];
  max_error: number;
  sequence_start: number;
}

export const structureSources: Record<StructureSource, string> = {
  alphafold_db: "AlphaFold DB 已有结构",
  esmfold: "ESMFold v1 实时预测",
  upload: "上传结构",
};

export const residueKey = (residue: Pick<StructureResidue, "chain" | "number" | "insertion_code">) =>
  JSON.stringify([residue.chain, residue.number, residue.insertion_code]);

const endpoint = (id: string) => `/api/v1/tasks/${encodeURIComponent(id)}/structures`;

export function getStructures(id: string, signal?: AbortSignal) {
  return request<StructureWorkspace>(endpoint(id), { signal });
}

export function queryAlphaFold(id: string, accession: string) {
  return request<StructureArtifact>(`${endpoint(id)}/alphafold`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ accession }),
  });
}

export function uploadStructure(id: string, file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<StructureArtifact>(`${endpoint(id)}/upload`, { method: "POST", body: form });
}

export function submitPrediction(id: string) {
  return request<PredictionJob>(`${endpoint(id)}/esmfold`, { method: "POST" });
}

export function getPrediction(id: string, job: string, signal: AbortSignal) {
  return request<PredictionJob>(`${endpoint(id)}/predictions/${encodeURIComponent(job)}`, { signal });
}

export function structureFile(artifact: StructureArtifact, format: StructureFormat) {
  return `${endpoint(artifact.task_id)}/${encodeURIComponent(artifact.id)}/files/${format}`;
}

export function getPae(artifact: StructureArtifact, signal: AbortSignal) {
  return request<PredictedError>(`${endpoint(artifact.task_id)}/${encodeURIComponent(artifact.id)}/pae`, { signal });
}
