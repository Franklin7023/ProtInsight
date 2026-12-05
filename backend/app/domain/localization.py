from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.domain.annotation import Evidence

Compartment = Literal[
    "nucleus", "cytoplasm", "cell_membrane", "mitochondrion", "extracellular",
    "endoplasmic_reticulum", "plastid", "golgi", "lysosome_vacuole", "peroxisome",
]


class LocationScore(BaseModel):
    compartment: Compartment
    probability: float = Field(ge=0, le=1)
    predicted: bool


class LocalizationPrediction(BaseModel):
    accession: str
    sequence_sha256: str
    protein: str
    organism: str
    model: Literal["DeepLoc 2.1"]
    model_mode: Literal["Fast (ESM-1B)", "Slow (ProtT5)"] | None = None
    computed_at: datetime | None = None
    source_url: str
    source_record: str | None = None
    scores: list[LocationScore] = Field(min_length=10, max_length=10)
    membrane_types: list[str]

    @model_validator(mode="after")
    def check_compartments(self) -> "LocalizationPrediction":
        if len({score.compartment for score in self.scores}) != 10:
            raise ValueError("Prediction must include all ten distinct compartments.")
        return self


class LocationTerm(BaseModel):
    name: str
    id: str | None = None
    evidence: list[Evidence]


class AnnotatedLocation(BaseModel):
    location: LocationTerm
    topology: LocationTerm | None = None
    orientation: LocationTerm | None = None


class LocalizationNote(BaseModel):
    text: str
    evidence: list[Evidence]


class LocationGroup(BaseModel):
    molecule: str | None = None
    locations: list[AnnotatedLocation]
    notes: list[LocalizationNote]


class LocalizationAnnotation(BaseModel):
    task_id: UUID
    requested_accession: str
    accession: str
    protein: str
    organism: str | None = None
    retrieved_at: datetime
    uniprot_release: str | None = None
    uniprot_entry_version: int | None = None
    groups: list[LocationGroup]


class LocalizationWorkspace(BaseModel):
    reference_accession: str | None
    suggested_accession: str | None
    prediction: LocalizationPrediction | None
    annotation: LocalizationAnnotation | None
