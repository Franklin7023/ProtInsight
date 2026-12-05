from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.domain.structure import StructureSource

SecondaryClass = Literal["H", "E", "C"]


class SecondaryResidue(BaseModel):
    amino_acid: str
    state: SecondaryClass | None = None
    task_position: int | None = None
    chain: str | None = None
    number: int | None = None
    insertion_code: str = ""
    dssp_code: str | None = None
    prediction_score: float | None = None


class SecondaryResult(BaseModel):
    task_id: UUID
    source: Literal["s4pred", "dssp"]
    method_version: str
    source_url: str
    retrieved_at: datetime
    accession: str | None = None
    artifact_id: UUID | None = None
    residues: list[SecondaryResidue]


class SecondaryArtifactOption(BaseModel):
    id: UUID
    label: str
    source: StructureSource


class SecondaryWorkspace(BaseModel):
    reference_available: bool
    dssp_version: str | None
    artifacts: list[SecondaryArtifactOption]
