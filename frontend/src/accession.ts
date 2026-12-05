import type { AnalysisTask } from "./api";

const accessionPattern = /^(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})$/i;

export function accessionHint(task: AnalysisTask) {
  if (task.accession) return task.accession;
  const fastaId = task.fasta_id ?? "";
  const pipeAccession = /^(?:sp|tr)\|([^|]+)\|/i.exec(fastaId)?.[1];
  const candidate = pipeAccession ?? fastaId;
  return accessionPattern.test(candidate) ? candidate.toUpperCase() : "";
}
