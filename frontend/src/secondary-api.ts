import { request } from "./api";
import type { StructureArtifact } from "./structures-api";

export type SecondaryClass = "H" | "E" | "C";

export interface SecondaryResidue {
  amino_acid: string;
  state: SecondaryClass | null;
  task_position: number | null;
  chain: string | null;
  number: number | null;
  insertion_code: string;
  dssp_code: string | null;
  prediction_score: number | null;
}

export interface SecondaryResult {
  source: "s4pred" | "dssp";
  method_version: string;
  source_url: string;
  accession: string | null;
  artifact_id: string | null;
  residues: SecondaryResidue[];
}

export interface SecondaryWorkspace {
  reference_available: boolean;
  dssp_version: string | null;
  artifacts: Pick<StructureArtifact, "id" | "label" | "source">[];
}

const endpoint = (taskId: string) => `/api/v1/tasks/${encodeURIComponent(taskId)}/secondary-structure`;

export function getSecondaryWorkspace(taskId: string, signal: AbortSignal) {
  return request<SecondaryWorkspace>(endpoint(taskId), { signal });
}

export function getSecondaryResult(taskId: string, artifactId: string | null, signal: AbortSignal) {
  const source = artifactId ? `dssp/${encodeURIComponent(artifactId)}` : "s4pred";
  return request<SecondaryResult | null>(`${endpoint(taskId)}/${source}`, { signal });
}

export function runSecondaryAnalysis(taskId: string, artifactId: string | null, signal: AbortSignal) {
  const source = artifactId ? `dssp/${encodeURIComponent(artifactId)}` : "s4pred";
  return request<SecondaryResult>(`${endpoint(taskId)}/${source}`, { method: "POST", signal });
}
