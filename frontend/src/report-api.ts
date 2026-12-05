import { request } from "./api";
import type { AnalysisTask, FunctionalAnnotation, SequenceAnalysis } from "./api";
import type { LocalizationAnnotation, LocalizationPrediction } from "./localization-api";
import type { SecondaryClass, SecondaryResult } from "./secondary-api";
import type { StructureArtifact } from "./structures-api";

export interface PaeSummary {
  length: number;
  sequence_start: number;
  max_error: number;
  interval_means: number[][];
  matrix_url: string;
}

export interface ReportStructure {
  artifact: StructureArtifact;
  source_url: string | null;
  plddt: { mean: number; scored_residues: number; bands: { label: string; count: number }[] } | null;
  pae: PaeSummary | null;
}

export interface ReportSecondary {
  result: SecondaryResult;
  artifact_label: string | null;
  counts: Record<SecondaryClass, number>;
  unassigned: number;
}

export interface ReportSnapshot {
  schema_version: 1;
  generated_at: string;
  task: AnalysisTask;
  sequence_analysis: SequenceAnalysis | null;
  functional_annotation: FunctionalAnnotation | null;
  structures: ReportStructure[];
  secondary_structures: ReportSecondary[];
  localization_prediction: LocalizationPrediction | null;
  localization_annotation: LocalizationAnnotation | null;
}

const endpoint = (taskId: string) => `/api/v1/tasks/${encodeURIComponent(taskId)}/report`;

export function getReport(taskId: string, signal: AbortSignal) {
  return request<ReportSnapshot>(endpoint(taskId), { signal });
}

export function reportExport(taskId: string, format: "pdf" | "json" | "fasta") {
  return `${endpoint(taskId)}/${format}`;
}
