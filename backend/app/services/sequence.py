from datetime import UTC, datetime
from io import StringIO

from Bio import __version__ as biopython_version
from Bio.SeqIO.FastaIO import SimpleFastaParser
from Bio.SeqUtils.ProtParam import ProteinAnalysis

from app.domain.sequence import AminoAcidComposition, SequenceAnalysis
from app.domain.tasks import AnalysisTask, AnalysisTaskCreate, STANDARD_AMINO_ACIDS

MAX_FASTA_BYTES = 1024 * 1024


class FastaFormatError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def parse_fasta(content: bytes, name: str | None) -> AnalysisTaskCreate:
    try:
        text = content.decode("utf-8-sig").lstrip()
    except UnicodeDecodeError as exc:
        raise FastaFormatError("fasta_encoding", "FASTA must be encoded as UTF-8.") from exc

    if not text.startswith(">"):
        raise FastaFormatError("fasta_header", "FASTA must start with a > header.")

    records = SimpleFastaParser(StringIO(text, newline=None))
    title, sequence = next(records)
    if next(records, None) is not None:
        raise FastaFormatError("fasta_multiple_records", "Upload one FASTA record per task.")

    identifiers = title.split(maxsplit=1)
    if not identifiers:
        raise FastaFormatError("fasta_identifier", "The FASTA header must include an identifier.")

    return AnalysisTaskCreate(
        sequence=sequence,
        fasta_header=title,
        name=(name or "").strip() or identifiers[0][:160],
    )


def analyze_sequence(task: AnalysisTask) -> SequenceAnalysis:
    protein = ProteinAnalysis(task.sequence)
    counts = protein.count_amino_acids()
    percentages = protein.amino_acids_percent

    return SequenceAnalysis(
        task_id=task.id,
        sequence_hash=task.sequence_hash,
        generated_at=datetime.now(UTC),
        biopython_version=biopython_version,
        length=protein.length,
        composition=[
            AminoAcidComposition(
                residue=residue, count=counts[residue], percentage=percentages[residue]
            )
            for residue in sorted(STANDARD_AMINO_ACIDS)
        ],
        molecular_weight_da=protein.molecular_weight(),
        isoelectric_point=protein.isoelectric_point(),
        gravy=protein.gravy(),
        instability_index=protein.instability_index(),
        aromaticity_percentage=protein.aromaticity() * 100,
    )
