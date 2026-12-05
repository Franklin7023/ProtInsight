from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from pydantic import ValidationError

from app.domain.localization import (
    AnnotatedLocation,
    LocalizationAnnotation,
    LocalizationNote,
    LocalizationPrediction,
    LocationGroup,
    LocationTerm,
)
from app.domain.tasks import AnalysisTask
from app.services.annotation import AnnotationProvider, JsonObject, _evidence, _invalid_response

REFERENCE_DIRECTORY = Path(__file__).resolve().parents[1] / "reference"
REFERENCE_ACCESSIONS = {
    "338172777473ce287b6668ea874276747e5d243d9fca5aee87decf5dc17974ef": "Q8N2Z9",
    "45c7a28751fa41f6f5ffc1ab8d6b937e48eec54a1db5c9263123c5b7237dfd3c": "P0CK97",
}


@lru_cache(maxsize=2)
def _load_prediction(accession: str, sequence_hash: str) -> LocalizationPrediction | None:
    try:
        path = REFERENCE_DIRECTORY / f"{accession}.deeploc.json"
        result = LocalizationPrediction.model_validate_json(path.read_bytes())
    except (OSError, ValidationError):
        return None
    if result.accession != accession or result.sequence_sha256 != sequence_hash:
        return None
    return result


def prediction_for_task(task: AnalysisTask) -> LocalizationPrediction | None:
    accession = REFERENCE_ACCESSIONS.get(task.sequence_hash)
    return _load_prediction(accession, task.sequence_hash) if accession else None


def _objects(value: object) -> list[JsonObject]:
    if value is None:
        return []
    if isinstance(value, list) and all(isinstance(item, dict) for item in value):
        return value
    raise _invalid_response("UniProtKB")


def _term(raw: JsonObject | None) -> LocationTerm | None:
    if raw is None:
        return None
    if not isinstance(raw, dict) or not isinstance(raw.get("value"), str):
        raise _invalid_response("UniProtKB")
    return LocationTerm(name=raw["value"], id=raw.get("id"), evidence=_evidence(raw))


def _groups(record: JsonObject) -> list[LocationGroup]:
    groups = []
    for comment in _objects(record.get("comments")):
        if comment.get("commentType") != "SUBCELLULAR LOCATION":
            continue
        locations = []
        for raw in _objects(comment.get("subcellularLocations")):
            location = _term(raw.get("location"))
            if location is not None:
                locations.append(AnnotatedLocation(
                    location=location, topology=_term(raw.get("topology")), orientation=_term(raw.get("orientation")),
                ))
        notes = [LocalizationNote(text=note["value"], evidence=_evidence(note))
                 for note in _objects((comment.get("note") or {}).get("texts"))
                 if isinstance(note.get("value"), str)]
        if locations or notes:
            groups.append(LocationGroup(molecule=comment.get("molecule"), locations=locations, notes=notes))
    return groups


def lookup_localization(task: AnalysisTask, accession: str, provider: AnnotationProvider) -> LocalizationAnnotation:
    reference = provider.reference(task, accession)
    record = reference.record
    try:
        description = record.get("proteinDescription") or {}
        name = (description.get("recommendedName") or {}).get("fullName") or {}
        if not name:
            submitted = _objects(description.get("submissionNames"))
            name = submitted[0].get("fullName") or {} if submitted else {}
        return LocalizationAnnotation(
            task_id=task.id, requested_accession=accession, accession=reference.accession,
            protein=name.get("value") or reference.accession,
            organism=(record.get("organism") or {}).get("scientificName"), retrieved_at=datetime.now(UTC),
            uniprot_release=reference.release, uniprot_entry_version=(record.get("entryAudit") or {}).get("entryVersion"),
            groups=_groups(record),
        )
    except (AttributeError, TypeError, ValidationError) as exc:
        raise _invalid_response("UniProtKB") from exc
