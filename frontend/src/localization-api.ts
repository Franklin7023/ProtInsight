import { request } from "./api";
import type { AnnotationEvidence } from "./api";

export type Compartment = "nucleus" | "cytoplasm" | "cell_membrane" | "mitochondrion" | "extracellular"
  | "endoplasmic_reticulum" | "plastid" | "golgi" | "lysosome_vacuole" | "peroxisome";

export interface LocalizationPrediction {
  accession: string;
  protein: string;
  organism: string;
  model: "DeepLoc 2.1";
  model_mode: "Fast (ESM-1B)" | "Slow (ProtT5)" | null;
  computed_at: string | null;
  source_url: string;
  source_record: string | null;
  scores: { compartment: Compartment; probability: number; predicted: boolean }[];
  membrane_types: string[];
}

export interface LocationTerm {
  name: string;
  id: string | null;
  evidence: AnnotationEvidence[];
}

export interface LocalizationAnnotation {
  accession: string;
  requested_accession: string;
  protein: string;
  organism: string | null;
  retrieved_at: string;
  uniprot_release: string | null;
  uniprot_entry_version: number | null;
  groups: {
    molecule: string | null;
    locations: { location: LocationTerm; topology: LocationTerm | null; orientation: LocationTerm | null }[];
    notes: { text: string; evidence: AnnotationEvidence[] }[];
  }[];
}

export interface LocalizationWorkspace {
  reference_accession: string | null;
  suggested_accession: string | null;
  prediction: LocalizationPrediction | null;
  annotation: LocalizationAnnotation | null;
}

const endpoint = (taskId: string) => `/api/v1/tasks/${encodeURIComponent(taskId)}/localization`;

export function getLocalization(taskId: string, signal: AbortSignal) {
  return request<LocalizationWorkspace>(endpoint(taskId), { signal });
}

export function lookupLocalization(taskId: string, accession: string, signal: AbortSignal) {
  return request<LocalizationAnnotation>(`${endpoint(taskId)}/annotation`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ accession }), signal,
  });
}
