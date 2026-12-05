from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

StructureFormat = Literal["pdb", "cif"]
StructureSource = Literal["alphafold_db", "esmfold", "upload"]
PredictionStatus = Literal["queued", "running", "succeeded", "failed"]


class StructureResidue(BaseModel):
    chain: str
    number: int
    insertion_code: str
    name: str
    task_position: int | None = None
    plddt: float | None = None


class StructureArtifact(BaseModel):
    id: UUID
    task_id: UUID
    source: StructureSource
    label: str
    accession: str | None = None
    version: int | None = None
    created_at: datetime
    formats: list[StructureFormat]
    chain_count: int
    atom_count: int
    residues: list[StructureResidue]
    confidence_source: str | None = None
    pae_status: Literal["available", "unavailable", "too_large"] = "unavailable"


class PredictedError(BaseModel):
    matrix: list[list[float]]
    max_error: float
    sequence_start: int


@dataclass
class StructureBundle:
    artifact: StructureArtifact
    files: dict[StructureFormat, bytes]
    pae: bytes | None = None


class PredictionJob(BaseModel):
    id: UUID
    task_id: UUID
    status: PredictionStatus
    created_at: datetime
    artifact_id: UUID | None = None
    error: str | None = None


class StructureWorkspace(BaseModel):
    artifacts: list[StructureArtifact]
    prediction: PredictionJob | None
    reference_prediction_available: bool
    verified_accession: str | None = None
