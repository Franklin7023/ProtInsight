import json
from collections import Counter
from datetime import UTC, datetime
from functools import lru_cache
from statistics import fmean
from urllib.parse import quote
from zlib import decompress

from app.domain.report import ConfidenceBand, PaeSummary, PlddtSummary, ReportSecondary, ReportSnapshot, ReportStructure
from app.domain.structure import StructureArtifact
from app.domain.tasks import AnalysisTask
from app.services.localization import prediction_for_task
from app.storage.tasks import TaskStore

PLDDT_BANDS = [(90, 101, "≥ 90"), (70, 90, "70 - <90"), (50, 70, "50 - <70"), (0, 50, "< 50")]
PAE_PREVIEW_SIZE = 32


def fasta_file(task: AnalysisTask) -> bytes:
    label = task.fasta_header or task.accession or task.name or f"ProtInsight_{task.id}"
    header = " ".join(label.strip().lstrip(">").split()) or f"ProtInsight_{task.id}"
    rows = [task.sequence[index:index + 60] for index in range(0, len(task.sequence), 60)]
    return ("\n".join([f">{header}", *rows]) + "\n").encode("utf-8")


def _report_plddt(artifact: StructureArtifact) -> PlddtSummary | None:
    values = [residue.plddt for residue in artifact.residues if residue.plddt is not None]
    if not values:
        return None
    return PlddtSummary(
        mean=fmean(values), scored_residues=len(values),
        bands=[ConfidenceBand(label=label, count=sum(low <= value < high for value in values))
               for low, high, label in PLDDT_BANDS],
    )


@lru_cache(maxsize=4)
def _pae_preview(compressed: bytes) -> tuple[int, int, float, list[list[float]]]:
    data = json.loads(decompress(compressed))
    matrix = data["matrix"]
    length = len(matrix)
    size = min(PAE_PREVIEW_SIZE, length)
    edges = [index * length // size for index in range(size + 1)]
    bins = list(zip(edges[:-1], edges[1:], strict=True))
    preview = []
    for top, bottom in bins:
        rows = matrix[top:bottom]
        preview.append([
            round(sum(sum(row[left:right]) for row in rows) / ((bottom - top) * (right - left)), 3)
            for left, right in bins
        ])
    return length, data["sequence_start"], data["max_error"], preview


def _report_structure(artifact: StructureArtifact, compressed_pae: bytes | None) -> ReportStructure:
    pae = None
    if artifact.pae_status == "available" and compressed_pae:
        length, start, maximum, preview = _pae_preview(compressed_pae)
        pae = PaeSummary(
            length=length, sequence_start=start, max_error=maximum, interval_means=preview,
            matrix_url=f"/api/v1/tasks/{artifact.task_id}/structures/{artifact.id}/pae",
        )
    source_url = None
    if artifact.source == "alphafold_db" and artifact.accession:
        source_url = f"https://alphafold.ebi.ac.uk/entry/{quote(artifact.accession, safe='')}"
    if artifact.source == "esmfold":
        source_url = "https://github.com/Biohub/esm-archive"
    return ReportStructure(artifact=artifact, source_url=source_url, plddt=_report_plddt(artifact), pae=pae)


def build_report(task: AnalysisTask, store: TaskStore) -> ReportSnapshot:
    stored = store.report_analyses(task.id)
    structures = [_report_structure(artifact, raw) for artifact, raw in stored.structures]
    labels = {structure.artifact.id: structure.artifact.label for structure in structures}
    secondary = []
    for result in stored.secondary:
        counts = Counter(residue.state for residue in result.residues)
        secondary.append(ReportSecondary(
            result=result, artifact_label=labels.get(result.artifact_id),
            counts={"H": counts["H"], "E": counts["E"], "C": counts["C"]}, unassigned=counts[None],
        ))
    return ReportSnapshot(
        generated_at=datetime.now(UTC), task=task, sequence_analysis=stored.sequence,
        functional_annotation=stored.annotation, structures=structures, secondary_structures=secondary,
        localization_prediction=prediction_for_task(task), localization_annotation=stored.localization,
    )
