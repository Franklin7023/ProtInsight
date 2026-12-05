from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class AminoAcidComposition(BaseModel):
    residue: str
    count: int
    percentage: float


class SequenceAnalysis(BaseModel):
    task_id: UUID
    sequence_hash: str
    generated_at: datetime
    biopython_version: str
    length: int
    composition: list[AminoAcidComposition]
    molecular_weight_da: float
    isoelectric_point: float
    gravy: float
    instability_index: float
    aromaticity_percentage: float
