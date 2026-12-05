from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote, urljoin, urlsplit

import httpx2

from app.domain.annotation import (
    ACCESSION_PATTERN,
    DatabaseReference,
    Evidence,
    FeatureAnnotation,
    FunctionalAnnotation,
    GoAnnotation,
    InterProStatus,
    ResidueRange,
)
from app.domain.tasks import AnalysisTask

UNIPROT_API = "https://rest.uniprot.org"
INTERPRO_API = "https://www.ebi.ac.uk/interpro/api"
MAX_INTERPRO_PAGES = 12
UNIPROT_FEATURES = {
    "Domain": "domain",
    "Repeat": "repeat",
    "Active site": "active_site",
    "Binding site": "binding_site",
}
REFERENCE_URLS = {
    "InterPro": "https://www.ebi.ac.uk/interpro/entry/InterPro/{}/",
    "Pfam": "https://www.ebi.ac.uk/interpro/entry/pfam/{}/",
    "SMART": "https://www.ebi.ac.uk/interpro/entry/smart/{}/",
    "PROSITE": "https://prosite.expasy.org/{}",
    "CDD": "https://www.ncbi.nlm.nih.gov/Structure/cdd/cddsrv.cgi?uid={}",
    "PANTHER": "https://www.pantherdb.org/panther/family.do?clsAccession={}",
    "PDB": "https://www.rcsb.org/structure/{}",
}

JsonObject = dict[str, Any]


@dataclass(frozen=True)
class VerifiedUniProt:
    record: JsonObject
    accession: str
    release: str | None


class AnnotationError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code


class AnnotationProvider:
    def __init__(self, transport: httpx2.BaseTransport | None = None):
        self.transport = transport

    def lookup(self, task: AnalysisTask, accession: str) -> FunctionalAnnotation:
        with self._client() as client:
            reference = self._verified_uniprot(client, task, accession)
            record, canonical = reference.record, reference.accession
            interpro_status, interpro_release, entries = self._interpro(client, canonical, task.sequence)

        cross_references = record.get("uniProtKBCrossReferences") or []
        features = _interpro_features(entries, canonical, len(task.sequence))
        features.extend(_uniprot_features(record, len(task.sequence)))
        description = record.get("proteinDescription") or {}
        recommended = description.get("recommendedName") or {}
        submitted = (description.get("submissionNames") or [{}])[0]
        protein_name = (
            (recommended.get("fullName") or {}).get("value")
            or (submitted.get("fullName") or {}).get("value")
            or canonical
        )

        return FunctionalAnnotation(
            task_id=task.id,
            sequence_hash=task.sequence_hash,
            requested_accession=accession,
            accession=canonical,
            protein_name=protein_name,
            organism=(record.get("organism") or {}).get("scientificName"),
            entry_type=record.get("entryType"),
            sequence_length=len(task.sequence),
            retrieved_at=datetime.now(UTC),
            uniprot_release=reference.release,
            uniprot_entry_version=(record.get("entryAudit") or {}).get("entryVersion"),
            interpro_release=interpro_release,
            interpro_status=interpro_status,
            features=features,
            go_terms=_go_annotations(cross_references),
            references=_database_references(cross_references),
        )

    def reference(self, task: AnalysisTask, accession: str) -> VerifiedUniProt:
        with self._client() as client:
            return self._verified_uniprot(client, task, accession)

    def _client(self) -> httpx2.Client:
        return httpx2.Client(
            transport=self.transport,
            timeout=httpx2.Timeout(12, connect=5),
            headers={"Accept": "application/json", "User-Agent": "ProtInsight/0.1"},
        )

    def _verified_uniprot(self, client: httpx2.Client, task: AnalysisTask, accession: str) -> VerifiedUniProt:
        response = self._uniprot(client, accession)
        record = _json_object(response, "UniProtKB")
        reference_sequence = record.get("sequence")
        if not isinstance(reference_sequence, dict) or not isinstance(reference_sequence.get("value"), str):
            raise _invalid_response("UniProtKB")
        if reference_sequence["value"] != task.sequence:
            raise AnnotationError(
                409, "annotation_sequence_mismatch",
                "The task sequence does not match the UniProtKB reference sequence.",
            )
        canonical = record.get("primaryAccession", "")
        if not isinstance(canonical, str) or not ACCESSION_PATTERN.fullmatch(canonical):
            raise _invalid_response("UniProtKB")
        return VerifiedUniProt(record, canonical, response.headers.get("x-uniprot-release"))

    def _uniprot(self, client: httpx2.Client, accession: str) -> httpx2.Response:
        url = f"{UNIPROT_API}/uniprotkb/{accession}.json"
        response = _get(client, url, "UniProtKB", allow_missing=True, allow_redirect=True)
        if response.is_redirect:
            target = urlsplit(urljoin(url, response.headers.get("location", "")))
            prefix, suffix = "/uniprotkb/", ".json"
            target_accession = target.path.removeprefix(prefix).removesuffix(suffix)
            if (
                target.scheme != "https" or target.netloc != "rest.uniprot.org"
                or target.path != f"{prefix}{target_accession}{suffix}"
                or not ACCESSION_PATTERN.fullmatch(target_accession)
            ):
                raise _invalid_response("UniProtKB")
            response = _get(client, target.geturl(), "UniProtKB", allow_missing=True)
        if response.status_code in (204, 404):
            raise AnnotationError(404, "uniprot_record_not_found", "UniProtKB entry not found.")
        return response

    def _interpro(
        self, client: httpx2.Client, accession: str, sequence: str
    ) -> tuple[InterProStatus, str | None, list[JsonObject]]:
        protein_url = f"{INTERPRO_API}/protein/uniprot/{accession}/"
        protein = _get(client, protein_url, "InterPro", allow_missing=True)
        release = protein.headers.get("interpro-version")
        if protein.status_code in (204, 404):
            return "not_found", release, []

        metadata = _json_object(protein, "InterPro").get("metadata")
        if not isinstance(metadata, dict) or str(metadata.get("accession", "")).upper() != accession:
            raise _invalid_response("InterPro")
        if metadata.get("sequence") != sequence:
            return "sequence_mismatch", release, []

        base_url = f"{INTERPRO_API}/entry/interpro/protein/uniprot/{accession}/"
        expected_path = urlsplit(base_url).path
        next_url = f"{base_url}?page_size=100"
        entries: list[JsonObject] = []
        seen: set[str] = set()
        for _ in range(MAX_INTERPRO_PAGES):
            if next_url in seen:
                raise _invalid_response("InterPro")
            seen.add(next_url)
            page = _get(client, next_url, "InterPro", allow_missing=True)
            page_release = page.headers.get("interpro-version")
            if release and page_release and release != page_release:
                raise _invalid_response("InterPro")
            release = release or page_release
            if page.status_code in (204, 404) and len(seen) == 1:
                return "matched", release, entries
            data = _json_object(page, "InterPro")
            rows = data.get("results")
            if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                raise _invalid_response("InterPro")
            entries.extend(rows)
            link = data.get("next")
            if not link:
                return "matched", release, entries
            if not isinstance(link, str):
                raise _invalid_response("InterPro")
            target = urlsplit(urljoin(next_url, link))
            if target.scheme != "https" or target.netloc != "www.ebi.ac.uk" or target.path != expected_path:
                raise _invalid_response("InterPro")
            next_url = target.geturl()
        raise _invalid_response("InterPro")


def _invalid_response(source: str) -> AnnotationError:
    return AnnotationError(502, "annotation_bad_response", f"{source} returned an unexpected response.")


def _get(
    client: httpx2.Client, url: str, source: str, *, allow_missing: bool = False, allow_redirect: bool = False
) -> httpx2.Response:
    try:
        response = client.get(url)
    except httpx2.RequestError as exc:
        raise AnnotationError(503, "annotation_service_unavailable", f"{source} is temporarily unavailable.") from exc

    if (
        response.status_code == 200
        or (allow_missing and response.status_code in (204, 404))
        or (allow_redirect and response.is_redirect)
    ):
        return response
    if response.status_code in (408, 429) or response.status_code >= 500:
        raise AnnotationError(503, "annotation_service_unavailable", f"{source} is temporarily unavailable.")
    raise _invalid_response(source)


def _json_object(response: httpx2.Response, source: str) -> JsonObject:
    try:
        data = response.json()
    except ValueError as exc:
        raise _invalid_response(source) from exc
    if not isinstance(data, dict):
        raise _invalid_response(source)
    return data


def _residue_range(start: Any, end: Any, length: int) -> ResidueRange | None:
    if type(start) is int and type(end) is int and 1 <= start <= end <= length:
        return ResidueRange(start=start, end=end)
    return None


def _interpro_features(
    entries: list[JsonObject], accession: str, length: int
) -> list[FeatureAnnotation]:
    features: list[FeatureAnnotation] = []
    for entry in entries:
        metadata = entry.get("metadata") or {}
        if not metadata.get("accession") or not metadata.get("type"):
            continue
        feature_id = metadata["accession"]
        ranges: dict[tuple[int, int], ResidueRange] = {}
        for protein in entry.get("proteins") or []:
            if protein.get("accession", "").upper() != accession or protein.get("protein_length") != length:
                continue
            for location in protein.get("entry_protein_locations") or []:
                for fragment in location.get("fragments") or []:
                    region = _residue_range(fragment.get("start"), fragment.get("end"), length)
                    if region is not None:
                        ranges[(region.start, region.end)] = region
        features.append(FeatureAnnotation(
            id=feature_id,
            name=metadata.get("name") or feature_id,
            kind=metadata["type"],
            source="InterPro",
            ranges=[ranges[key] for key in sorted(ranges)],
        ))
    return features


def _uniprot_features(record: JsonObject, length: int) -> list[FeatureAnnotation]:
    features: list[FeatureAnnotation] = []
    for index, feature in enumerate(record.get("features") or []):
        kind = UNIPROT_FEATURES.get(feature.get("type"))
        if kind is None:
            continue
        location = feature.get("location") or {}
        start, end = location.get("start") or {}, location.get("end") or {}
        if location.get("sequence") or any(pos.get("modifier") not in (None, "EXACT") for pos in (start, end)):
            continue
        region = _residue_range(start.get("value"), end.get("value"), length)
        if region is None:
            continue
        features.append(FeatureAnnotation(
            id=f"uniprot-{index}",
            kind=kind,
            name=feature.get("description") or (feature.get("ligand") or {}).get("name") or feature["type"],
            source="UniProtKB",
            ranges=[region],
            evidence=_evidence(feature),
        ))
    return features


def _evidence(record: JsonObject) -> list[Evidence]:
    return [
        Evidence(code=item["evidenceCode"], source=item.get("source"), reference=item.get("id"))
        for item in record.get("evidences") or []
        if item.get("evidenceCode")
    ]


def _properties(record: JsonObject) -> dict[str, str]:
    return {
        item["key"]: item["value"]
        for item in record.get("properties") or []
        if isinstance(item.get("key"), str) and isinstance(item.get("value"), str)
    }


def _go_annotations(cross_references: list[JsonObject]) -> list[GoAnnotation]:
    results: dict[str, GoAnnotation] = {}
    for record in cross_references:
        if record.get("database") != "GO" or not record.get("id"):
            continue
        properties = _properties(record)
        aspect, _, label = properties.get("GoTerm", "").partition(":")
        if aspect not in ("F", "P", "C") or not label:
            continue
        identifier = record["id"]
        annotation = results.get(identifier)
        if annotation is None:
            annotation = GoAnnotation(id=identifier, term=label, aspect=aspect, assignments=[], evidence=[])
            results[identifier] = annotation
        assignment = properties.get("GoEvidenceType")
        if assignment and assignment not in annotation.assignments:
            annotation.assignments.append(assignment)
        for item in _evidence(record):
            if item not in annotation.evidence:
                annotation.evidence.append(item)
    return list(results.values())


def _database_references(cross_references: list[JsonObject]) -> list[DatabaseReference]:
    references: dict[tuple[str, str], DatabaseReference] = {}
    for record in cross_references:
        database, identifier = record.get("database"), record.get("id")
        template = REFERENCE_URLS.get(database)
        if not template or not isinstance(identifier, str) or not identifier:
            continue
        references[(database, identifier)] = DatabaseReference(
            database=database,
            id=identifier,
            name=_properties(record).get("EntryName"),
            url=template.format(quote(identifier, safe="")),
        )
    return list(references.values())
