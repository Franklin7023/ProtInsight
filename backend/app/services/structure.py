import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from io import StringIO
from pathlib import PurePosixPath
from urllib.parse import urlsplit
from uuid import uuid4
from zlib import compress

import httpx2
from Bio.Data.PDBData import protein_letters_3to1_extended
from Bio.PDB import MMCIFParser, PDBParser
from Bio.PDB.PDBExceptions import PDBConstructionException

from app.domain.structure import (
    PredictedError,
    StructureArtifact,
    StructureBundle,
    StructureFormat,
    StructureResidue,
    StructureSource,
)
from app.domain.tasks import AnalysisTask

MAX_COORDINATE_BYTES = 8 * 1024 * 1024
MAX_ATOMS = 100_000
MAX_PAE_BYTES = 8 * 1024 * 1024
MAX_PAE_RESIDUES = 1400
ALPHAFOLD_HOST = "alphafold.ebi.ac.uk"
REFERENCE_ACCESSION = "P69905"
REFERENCE_DIGEST = "14725a10598943a7aa719eed7d24c7fee599192a6c63c75b051ee6f156341242"


class StructureError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code


@dataclass
class Coordinates:
    residues: list[StructureResidue]
    sequence: str
    atom_count: int
    ca_b_factors: list[float | None]

    @property
    def chain_count(self) -> int:
        return len({residue.chain for residue in self.residues})


def reference_prediction_available(task: AnalysisTask) -> bool:
    return sha256(task.sequence.encode("ascii")).hexdigest() == REFERENCE_DIGEST


def _parse_coordinates(data: bytes, format: StructureFormat) -> Coordinates:
    if not data or len(data) > MAX_COORDINATE_BYTES:
        raise StructureError(413, "structure_file_size", "The structure file must be between 1 byte and 8 MiB.")
    try:
        text = StringIO(data.decode("utf-8-sig"))
        parser = PDBParser(QUIET=True) if format == "pdb" else MMCIFParser(QUIET=True)
        first = next(parser.get_structure("structure", text).get_models())
        atom_count = 0
        for atom in first.get_atoms():
            atom_count += 1
            if not all(math.isfinite(coordinate) for coordinate in atom.coord):
                raise ValueError("Non-finite coordinate")
    except (PDBConstructionException, KeyError, ValueError, StopIteration, TypeError, IndexError, OverflowError) as exc:
        raise StructureError(422, "structure_parse_error", "The file has no readable protein coordinates.") from exc

    if atom_count > MAX_ATOMS:
        raise StructureError(413, "structure_atom_limit", "The first model exceeds the 100,000-atom limit.")

    residues = []
    letters = []
    ca_b_factors = []
    for chain in first:
        for residue in chain:
            name = residue.get_resname().upper()
            letter = protein_letters_3to1_extended.get(name)
            if letter is None:
                continue
            _, number, insertion_code = residue.id
            residues.append(StructureResidue(
                chain=chain.id.strip(), number=number, insertion_code=insertion_code.strip(), name=name
            ))
            letters.append(letter)
            ca_b_factors.append(float(residue["CA"].bfactor) if "CA" in residue else None)

    if not residues:
        raise StructureError(422, "structure_parse_error", "The first model contains no protein residues.")
    return Coordinates(residues, "".join(letters), atom_count, ca_b_factors)


def _bundle(
    task: AnalysisTask,
    files: dict[StructureFormat, bytes],
    coordinates: Coordinates,
    source: StructureSource,
    label: str,
    *,
    accession: str | None = None,
    version: int | None = None,
    task_start: int | None = None,
    scores: list[float] | None = None,
    confidence_source: str | None = None,
    pae: bytes | None = None,
    pae_too_large: bool = False,
) -> StructureBundle:
    for index, residue in enumerate(coordinates.residues):
        if task_start is not None:
            residue.task_position = task_start + index
        if scores is not None:
            residue.plddt = scores[index]

    artifact = StructureArtifact(
        id=uuid4(), task_id=task.id, source=source, label=label, accession=accession,
        version=version, created_at=datetime.now(UTC), formats=list(files),
        chain_count=coordinates.chain_count, atom_count=coordinates.atom_count,
        residues=coordinates.residues, confidence_source=confidence_source,
        pae_status="available" if pae else "too_large" if pae_too_large else "unavailable",
    )
    return StructureBundle(artifact, files, pae)


def import_coordinates(task: AnalysisTask, filename: str, data: bytes) -> StructureBundle:
    name = PurePosixPath(filename.replace("\\", "/")).name
    extension = PurePosixPath(name).suffix.lower()
    if extension not in (".pdb", ".cif", ".mmcif"):
        raise StructureError(422, "structure_format", "Upload a PDB or mmCIF coordinate file.")
    format: StructureFormat = "pdb" if extension == ".pdb" else "cif"
    coordinates = _parse_coordinates(data, format)
    matching = coordinates.chain_count == 1 and coordinates.sequence == task.sequence
    return _bundle(task, {format: data}, coordinates, "upload", name[:160], task_start=1 if matching else None)


class StructureProvider:
    def __init__(self, transport: httpx2.BaseTransport | None = None):
        self.transport = transport

    def _client(self, duration: int) -> httpx2.Client:
        return httpx2.Client(transport=self.transport, timeout=httpx2.Timeout(duration, connect=5))

    def alphafold(self, task: AnalysisTask, accession: str) -> StructureBundle:
        with self._client(16) as client:
            raw = _remote_bytes(client, f"https://{ALPHAFOLD_HOST}/api/prediction/{accession}", optional=True)
            if raw is None:
                raise StructureError(404, "structure_not_found", "AlphaFold DB has no model for this accession.")
            models = _json(raw)
            if not isinstance(models, list):
                raise _bad_response()
            options = [
                item for item in models if isinstance(item, dict)
                and item.get("uniprotSequence") == task.sequence
                and isinstance(item.get("sequence"), str)
            ]
            if not models:
                raise StructureError(404, "structure_not_found", "AlphaFold DB has no model for this accession.")
            if not options:
                raise StructureError(409, "structure_sequence_mismatch", "The AlphaFold DB sequence differs from the task.")
            record = max(options, key=lambda model: len(model["sequence"]))
            start, end = record.get("uniprotStart"), record.get("uniprotEnd")
            if (
                type(start) is not int or type(end) is not int
                or not (1 <= start <= end <= len(task.sequence))
                or task.sequence[start - 1:end] != record["sequence"]
            ):
                raise _bad_response()
            files: dict[StructureFormat, bytes] = {}
            for format, key in (("pdb", "pdbUrl"), ("cif", "cifUrl")):
                content = _alphafold_file(client, record.get(key), MAX_COORDINATE_BYTES)
                if content is not None:
                    files[format] = content
            if not files:
                raise _bad_response()
            primary_format, content = next(iter(files.items()))
            coordinates = _parse_coordinates(content, primary_format)
            if coordinates.chain_count != 1 or coordinates.sequence != record["sequence"]:
                raise _bad_response()
            for other_format, other_content in files.items():
                if other_format != primary_format:
                    other = _parse_coordinates(other_content, other_format)
                    if other.sequence != coordinates.sequence or other.residues != coordinates.residues:
                        raise _bad_response()

            scores = _alphafold_scores(client, record.get("plddtDocUrl"), coordinates)
            pae, pae_too_large = _alphafold_pae(client, record.get("paeDocUrl"), len(coordinates.residues), start)
        return _bundle(
            task, files, coordinates, "alphafold_db", str(record.get("entryId") or accession),
            accession=accession, version=record.get("latestVersion"), task_start=start,
            scores=scores, confidence_source="AlphaFold DB confidence JSON" if scores else None,
            pae=pae, pae_too_large=pae_too_large,
        )

    def predict_reference(self, task: AnalysisTask) -> StructureBundle:
        if not reference_prediction_available(task):
            raise StructureError(422, "structure_reference_only", "Live prediction is limited to the P69905 public reference.")
        with self._client(55) as client:
            public_record = _json(_remote_bytes(client, f"https://rest.uniprot.org/uniprotkb/{REFERENCE_ACCESSION}.json"))
            sequence = public_record.get("sequence", {}).get("value") if isinstance(public_record, dict) else None
            if not isinstance(sequence, str) or sha256(sequence.encode()).hexdigest() != REFERENCE_DIGEST:
                raise _bad_response()
            # The request body is the independently retrieved public reference, never task input.
            data = _remote_bytes(client, "https://api.esmatlas.com/foldSequence/v1/pdb/", body=sequence.encode("ascii"))
        coordinates = _parse_coordinates(data, "pdb")
        if coordinates.chain_count != 1 or coordinates.sequence != sequence:
            raise _bad_response()
        values = coordinates.ca_b_factors
        if not all(value is not None and 0 <= value <= 1 for value in values):
            raise _bad_response()
        return _bundle(
            task, {"pdb": data}, coordinates, "esmfold", f"ESMFold v1 · {REFERENCE_ACCESSION}",
            accession=REFERENCE_ACCESSION, task_start=1, scores=[value * 100 for value in values],
            confidence_source="ESM Atlas v1 Cα B-factor · 0–1 normalized to 0–100",
        )


def _bad_response() -> StructureError:
    return StructureError(502, "structure_bad_response", "The structure provider returned inconsistent data.")


def _remote_bytes(
    client: httpx2.Client, url: str, *, optional: bool = False,
    limit: int = MAX_COORDINATE_BYTES, body: bytes | None = None,
) -> bytes | None:
    try:
        method = "POST" if body is not None else "GET"
        with client.stream(method, url, content=body) as response:
            if optional and response.status_code in (204, 404):
                return None
            if response.status_code != 200:
                raise StructureError(503, "structure_provider_unavailable", "The structure provider is temporarily unavailable.")
            advertised_size = response.headers.get("content-length", "")
            if advertised_size.isdigit() and int(advertised_size) > limit:
                raise StructureError(413, "structure_file_size", "Provider response exceeds the file limit.")
            content = bytearray()
            for chunk in response.iter_bytes():
                if len(content) + len(chunk) > limit:
                    raise StructureError(413, "structure_file_size", "Provider response exceeds the file limit.")
                content.extend(chunk)
            return bytes(content)
    except httpx2.RequestError as exc:
        raise StructureError(503, "structure_provider_unavailable", "Could not reach the structure provider.") from exc


def _alphafold_file(client: httpx2.Client, url: str | None, limit: int) -> bytes | None:
    if not url:
        return None
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != ALPHAFOLD_HOST or not parsed.path.startswith("/files/"):
        raise _bad_response()
    return _remote_bytes(client, url, optional=True, limit=limit)


def _json(raw: bytes):
    try:
        return json.loads(raw)
    except (UnicodeError, ValueError, TypeError) as exc:
        raise _bad_response() from exc


def _alphafold_scores(client: httpx2.Client, url: str | None, coordinates: Coordinates) -> list[float] | None:
    content = _alphafold_file(client, url, MAX_COORDINATE_BYTES)
    if content is None:
        return None
    data = _json(content)
    if not isinstance(data, dict):
        raise _bad_response()
    scores = data.get("confidenceScore")
    if data.get("residueNumber") != [residue.number for residue in coordinates.residues]:
        raise _bad_response()
    if not isinstance(scores, list) or len(scores) != len(coordinates.residues):
        raise _bad_response()
    if not all(type(value) in (int, float) and 0 <= value <= 100 for value in scores):
        raise _bad_response()
    return scores


def _alphafold_pae(
    client: httpx2.Client, url: str | None, length: int, sequence_start: int
) -> tuple[bytes | None, bool]:
    if not url:
        return None, False
    if length > MAX_PAE_RESIDUES:
        return None, True
    try:
        content = _alphafold_file(client, url, MAX_PAE_BYTES)
    except StructureError as exc:
        if exc.status == 413:
            return None, True
        raise
    if content is None:
        return None, False
    packet = _json(content)
    if not isinstance(packet, list) or not packet or not isinstance(packet[0], dict):
        raise _bad_response()
    matrix = packet[0].get("predicted_aligned_error")
    maximum = packet[0].get("max_predicted_aligned_error")
    if (
        type(maximum) not in (int, float) or not math.isfinite(maximum) or maximum <= 0
        or not isinstance(matrix, list) or len(matrix) != length
        or any(not isinstance(row, list) or len(row) != length for row in matrix)
        or any(type(value) not in (int, float) or not 0 <= value <= maximum + 0.01 for row in matrix for value in row)
    ):
        raise _bad_response()
    normalized = PredictedError(matrix=matrix, max_error=maximum, sequence_start=sequence_start)
    return compress(normalized.model_dump_json().encode()), False
