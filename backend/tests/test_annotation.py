from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import httpx2
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.annotation import AnnotationProvider

ACCESSION = "P69905"
SEQUENCE = "ACDEFGHIKL"
INTERPRO_ENTRIES = f"/interpro/api/entry/interpro/protein/uniprot/{ACCESSION}/"
REFERENCE = {
    "primaryAccession": ACCESSION,
    "sequence": {"value": SEQUENCE},
    "proteinDescription": {"recommendedName": {"fullName": {"value": "Reference protein"}}},
    "organism": {"scientificName": "Homo sapiens"},
    "entryAudit": {"entryVersion": 3},
    "features": [{
        "type": "Binding site",
        "description": "Binding residue",
        "location": {"start": {"value": 3, "modifier": "EXACT"}, "end": {"value": 3, "modifier": "EXACT"}},
        "evidences": [{"evidenceCode": "ECO:0000269", "source": "PubMed", "id": "123"}],
    }],
    "uniProtKBCrossReferences": [
        {
            "database": "GO",
            "id": "GO:0003824",
            "properties": [{"key": "GoTerm", "value": "F:catalytic activity"},
                           {"key": "GoEvidenceType", "value": "IDA:UniProtKB"}],
        },
        {
            "database": "GO",
            "id": "GO:0003824",
            "properties": [{"key": "GoTerm", "value": "F:catalytic activity"},
                           {"key": "GoEvidenceType", "value": "IEA:InterPro"}],
        },
        {"database": "Pfam", "id": "PF00042"},
    ],
}


def interpro_entry(identifier, kind, intervals):
    return {
        "metadata": {"accession": identifier, "type": kind},
        "proteins": [{
            "accession": ACCESSION.lower(),
            "protein_length": len(SEQUENCE),
            "entry_protein_locations": [{
                "fragments": [{"start": start, "end": end} for start, end in intervals]
            }],
        }],
    }


class AnnotationApiTest(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.database = Path(temp.name) / "test.sqlite3"
        self.requests = []
        self.interpro_sequence = SEQUENCE
        self.available = True
        self.next_page = f"https://www.ebi.ac.uk{INTERPRO_ENTRIES}?cursor=next"
        provider = AnnotationProvider(httpx2.MockTransport(self.respond))
        self.client = self.enterContext(TestClient(create_app(self.database, provider)))

    def respond(self, request):
        self.requests.append((request.method, request.url.host, request.url.path))
        if request.url.host == "rest.uniprot.org":
            if request.url.path != f"/uniprotkb/{ACCESSION}.json":
                return httpx2.Response(404)
            return httpx2.Response(200, json=REFERENCE, headers={"x-uniprot-release": "test-uniprot"})
        if not self.available:
            return httpx2.Response(503)
        headers = {"interpro-version": "test-interpro"}
        if request.url.path == f"/interpro/api/protein/uniprot/{ACCESSION}/":
            return httpx2.Response(
                200, json={"metadata": {"accession": ACCESSION, "sequence": self.interpro_sequence}}, headers=headers
            )
        if request.url.path == INTERPRO_ENTRIES:
            if request.url.params.get("cursor"):
                entries = [interpro_entry("IPR000002", "conserved_site", [(4, 4), (0, 3), (1, 15)])]
                return httpx2.Response(200, json={"results": entries, "next": None}, headers=headers)
            entries = [interpro_entry("IPR000001", "domain", [(2, 4), (7, 9)])]
            return httpx2.Response(200, json={"results": entries, "next": self.next_page}, headers=headers)
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    def task_url(self, sequence=SEQUENCE):
        task = self.client.post("/api/v1/tasks", json={"sequence": sequence}).json()
        return f"/api/v1/tasks/{task['id']}/functional-annotation"

    def test_verified_annotation_coordinates_evidence_and_persistence(self):
        url = self.task_url()
        self.assertIsNone(self.client.get(url).json())
        response = self.client.post(url, json={"accession": " p69905 "})
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result["accession"], ACCESSION)
        self.assertEqual(result["uniprot_release"], "test-uniprot")
        self.assertEqual(result["interpro_release"], "test-interpro")
        domain, conserved, binding = result["features"]
        self.assertEqual(domain["ranges"], [{"start": 2, "end": 4}, {"start": 7, "end": 9}])
        self.assertEqual(conserved["ranges"], [{"start": 4, "end": 4}])
        self.assertEqual(binding["evidence"][0]["reference"], "123")
        self.assertEqual(len(result["go_terms"]), 1)
        self.assertEqual(result["go_terms"][0]["assignments"], ["IDA:UniProtKB", "IEA:InterPro"])
        self.assertEqual(result["references"][0]["database"], "Pfam")
        self.assertEqual(len(self.requests), 4)
        self.assertTrue(all(method == "GET" for method, _, _ in self.requests))
        with TestClient(create_app(self.database)) as restarted:
            self.assertEqual(restarted.get(url).json(), result)

    def test_same_length_mismatch_never_queries_interpro(self):
        url = self.task_url("VCDEFGHIKL")
        response = self.client.post(url, json={"accession": ACCESSION})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"][0]["type"], "annotation_sequence_mismatch")
        self.assertEqual(len(self.requests), 1)
        self.assertIsNone(self.client.get(url).json())

    def test_interpro_sequence_drift_preserves_only_verified_uniprot_features(self):
        self.interpro_sequence = "VCDEFGHIKL"
        response = self.client.post(self.task_url(), json={"accession": ACCESSION})
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["interpro_status"], "sequence_mismatch")
        self.assertEqual([entry["source"] for entry in result["features"]], ["UniProtKB"])
        self.assertEqual(len(self.requests), 2)

    def test_provider_failure_leaves_previous_snapshot_readable(self):
        url = self.task_url()
        saved = self.client.post(url, json={"accession": ACCESSION}).json()
        self.available = False
        response = self.client.post(url, json={"accession": ACCESSION})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.client.get(url).json(), saved)

    def test_invalid_and_missing_accessions(self):
        url = self.task_url()
        self.assertEqual(self.client.post(url, json={"accession": "P69905-2"}).status_code, 422)
        self.assertFalse(self.requests)
        missing = self.client.post(url, json={"accession": "P00000"})
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json()["detail"][0]["type"], "uniprot_record_not_found")

    def test_pagination_keeps_requests_on_the_reference_endpoint(self):
        self.next_page = "https://example.com/interpro"
        url = self.task_url()
        self.assertEqual(self.client.post(url, json={"accession": ACCESSION}).status_code, 502)
        self.assertEqual(len(self.requests), 3)
