import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_core import PydanticCustomError

ACCESSION_PATTERN = re.compile(
    r"(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})"
)
InterProStatus = Literal["matched", "not_found", "sequence_mismatch"]


class AnnotationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    accession: str

    @field_validator("accession")
    @classmethod
    def normalize_accession(cls, value: str) -> str:
        if not value.isascii() or not ACCESSION_PATTERN.fullmatch(value.upper()):
            raise PydanticCustomError(
                "invalid_uniprot_accession",
                "Enter a 6- or 10-character UniProtKB accession without an isoform suffix.",
            )
        return value.upper()


class ResidueRange(BaseModel):
    start: int = Field(ge=1)
    end: int = Field(ge=1)


class Evidence(BaseModel):
    code: str
    source: str | None = None
    reference: str | None = None


class FeatureAnnotation(BaseModel):
    id: str
    name: str
    kind: str
    source: Literal["InterPro", "UniProtKB"]
    ranges: list[ResidueRange]
    evidence: list[Evidence] = Field(default_factory=list)


class GoAnnotation(BaseModel):
    id: str
    term: str
    aspect: Literal["F", "P", "C"]
    assignments: list[str]
    evidence: list[Evidence]


class DatabaseReference(BaseModel):
    database: str
    id: str
    name: str | None
    url: str


class FunctionalAnnotation(BaseModel):
    task_id: UUID
    sequence_hash: str
    requested_accession: str
    accession: str
    protein_name: str
    organism: str | None
    entry_type: str | None
    sequence_length: int
    retrieved_at: datetime
    uniprot_release: str | None
    uniprot_entry_version: int | None
    interpro_release: str | None
    interpro_status: InterProStatus
    features: list[FeatureAnnotation]
    go_terms: list[GoAnnotation]
    references: list[DatabaseReference]
