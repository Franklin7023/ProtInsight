from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator
from pydantic_core import PydanticCustomError

STANDARD_AMINO_ACIDS = frozenset("ACDEFGHIKLMNPQRSTVWY")
MAX_SEQUENCE_LENGTH = 10_000


class AnalysisTaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    sequence: str = Field(
        min_length=1,
        description="Single protein sequence. Internal whitespace is ignored.",
    )
    name: str | None = Field(default=None, max_length=160)
    fasta_header: str | None = Field(default=None, max_length=500)
    accession: str | None = Field(default=None, max_length=40)
    organism: str | None = Field(default=None, max_length=160)

    @field_validator("sequence")
    @classmethod
    def normalize_sequence(cls, value: str) -> str:
        compact = "".join(value.split())
        if len(compact) > MAX_SEQUENCE_LENGTH:
            raise PydanticCustomError(
                "sequence_too_long",
                "Sequence must have at most {limit} residues.",
                {"limit": MAX_SEQUENCE_LENGTH},
            )

        for position, residue in enumerate(compact, start=1):
            if not residue.isascii() or residue.upper() not in STANDARD_AMINO_ACIDS:
                raise PydanticCustomError(
                    "invalid_amino_acid",
                    "Invalid amino acid at residue {position}.",
                    {"position": position},
                )

        return compact.upper()

    @field_validator("name", "fasta_header", "accession", "organism")
    @classmethod
    def empty_metadata_to_none(cls, value: str | None) -> str | None:
        return value or None


class AnalysisTask(AnalysisTaskCreate):
    id: UUID
    sequence_hash: str
    created_at: datetime

    @computed_field
    @property
    def fasta_id(self) -> str | None:
        return self.fasta_header.split(maxsplit=1)[0] if self.fasta_header else None

    @classmethod
    def create(cls, data: AnalysisTaskCreate) -> "AnalysisTask":
        return cls(
            **data.model_dump(),
            id=uuid4(),
            sequence_hash=sha256(data.sequence.encode("ascii")).hexdigest(),
            created_at=datetime.now(UTC),
        )
