from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.domain.annotation import FunctionalAnnotation
from app.domain.localization import LocalizationAnnotation, LocalizationPrediction
from app.domain.secondary import SecondaryClass, SecondaryResult
from app.domain.sequence import SequenceAnalysis
from app.domain.structure import StructureArtifact
from app.domain.tasks import AnalysisTask


class ConfidenceBand(BaseModel):
    label: str
    count: int


class PlddtSummary(BaseModel):
    mean: float
    scored_residues: int
    bands: list[ConfidenceBand]


class PaeSummary(BaseModel):
    length: int
    sequence_start: int
    max_error: float
    interval_means: list[list[float]]
    matrix_url: str


class ReportStructure(BaseModel):
    artifact: StructureArtifact
    source_url: str | None
    plddt: PlddtSummary | None
    pae: PaeSummary | None


class ReportSecondary(BaseModel):
    result: SecondaryResult
    artifact_label: str | None = None
    counts: dict[SecondaryClass, int]
    unassigned: int


class ReportSnapshot(BaseModel):
    schema_version: Literal[1] = 1
    generated_at: datetime
    task: AnalysisTask
    sequence_analysis: SequenceAnalysis | None
    functional_annotation: FunctionalAnnotation | None
    structures: list[ReportStructure]
    secondary_structures: list[ReportSecondary]
    localization_prediction: LocalizationPrediction | None
    localization_annotation: LocalizationAnnotation | None
