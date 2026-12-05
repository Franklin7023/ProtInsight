from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import httpx2
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.annotation import AnnotationProvider

PUBMED = {"evidenceCode": "ECO:0000269", "source": "PubMed", "id": "15990874"}
REFERENCE_SEQUENCE = (
    "MEEEAETEEQQRFSYQQRLKAAVHYTVGCLCEEVALDKEMQFSKQTIAAISELTFRQCENFAKDLEMFARHAKRTTINTEDVKLLARR"
    "SNSLLKYITDKSEEIAQINLERKAQKKKKSEDGSKNSRQPAEAGVVESEN"
)


class LocalizationApiTest(TestCase):
    def setUp(self):
        scratch = self.enterContext(TemporaryDirectory())
        self.database = Path(scratch) / "localization.sqlite3"
        self.requests = []
        self.provider = AnnotationProvider(httpx2.MockTransport(self.respond))
        self.client = self.enterContext(TestClient(create_app(self.database, annotation_provider=self.provider)))

    def respond(self, request):
        self.requests.append((request.method, request.url.path))
        if request.url.path == "/uniprotkb/P02768.json":
            return httpx2.Response(503)
        if request.url.path != "/uniprotkb/P00918.json":
            raise AssertionError(request.url)
        return httpx2.Response(200, headers={"x-uniprot-release": "test_release"}, json={
            "primaryAccession": "P00918",
            "organism": {"scientificName": "Homo sapiens"},
            "entryAudit": {"entryVersion": 42},
            "sequence": {"value": "ACDEF"},
            "comments": [{"commentType": "FUNCTION", "texts": [{"value": "Separate comment type"}]}, {
                "commentType": "SUBCELLULAR LOCATION", "molecule": "Isoform 1",
                "subcellularLocations": [{
                    "location": {"value": "Cell membrane", "id": "SL-0039", "evidences": [PUBMED]},
                    "topology": {"value": "Peripheral membrane protein", "id": "SL-9903"},
                    "orientation": {"value": "Cytoplasmic side"},
                }],
                "note": {"texts": [{"value": "Reported localization note.", "evidences": [PUBMED]}]},
            }],
        })

    def task(self, sequence="ACDEF", accession=None):
        response = self.client.post("/api/v1/tasks", json={"sequence": sequence, "accession": accession})
        self.assertEqual(response.status_code, 201, response.text)
        return f"/api/v1/tasks/{response.json()['id']}/localization"

    def test_uniprot_annotations_preserve_evidence_and_latest_successful_snapshot(self):
        url = self.task()
        before = self.client.get(url).json()
        self.assertIsNone(before["annotation"])
        self.assertIsNone(before["prediction"])
        self.assertEqual(self.requests, [])
        response = self.client.post(f"{url}/annotation", json={"accession": "p00918"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.requests, [("GET", "/uniprotkb/P00918.json")])
        annotation = response.json()
        self.assertEqual(annotation["uniprot_release"], "test_release")
        self.assertEqual(annotation["uniprot_entry_version"], 42)
        self.assertEqual(len(annotation["groups"]), 1)
        group = annotation["groups"][0]
        self.assertEqual(group["molecule"], "Isoform 1")
        location = group["locations"][0]
        self.assertEqual(location["topology"]["name"], "Peripheral membrane protein")
        self.assertEqual(location["orientation"]["name"], "Cytoplasmic side")
        self.assertEqual(location["location"]["id"], "SL-0039")
        self.assertEqual(location["location"]["evidence"], [{"code": "ECO:0000269", "source": "PubMed", "reference": "15990874"}])
        self.assertEqual(group["notes"][0]["evidence"], location["location"]["evidence"])
        self.assertEqual(self.client.post(f"{url}/annotation", json={"accession": "P02768"}).status_code, 503)
        with TestClient(create_app(self.database)) as restarted:
            result = restarted.get(url).json()
            self.assertEqual(result["annotation"], annotation)
            self.assertIsNone(result["prediction"])

    def test_mismatched_sequence_cannot_inherit_scores_or_database_annotations(self):
        url = self.task("ACDEG", "P00918")
        response = self.client.post(f"{url}/annotation", json={"accession": "P00918"})
        self.assertEqual(response.status_code, 409, response.text)
        workspace = self.client.get(url).json()
        self.assertIsNone(workspace["reference_accession"])
        self.assertIsNone(workspace["prediction"])
        self.assertIsNone(workspace["annotation"])

    def test_published_scores_require_full_reference_sequence(self):
        exact = self.task(REFERENCE_SEQUENCE)
        one_residue_off = self.task(REFERENCE_SEQUENCE[:-1] + "A", "Q8N2Z9")
        prediction = self.client.get(exact).json()["prediction"]
        self.assertEqual(prediction["accession"], "Q8N2Z9")
        self.assertEqual(prediction["model"], "DeepLoc 2.1")
        self.assertEqual(prediction["source_record"], "TCONS_00000245")
        self.assertEqual(len({row["compartment"] for row in prediction["scores"]}), 10)
        positive, = [row for row in prediction["scores"] if row["predicted"]]
        self.assertEqual(positive["compartment"], "nucleus")
        self.assertAlmostEqual(positive["probability"], 0.9371, places=6)
        self.assertIsNone(self.client.get(one_residue_off).json()["prediction"])
        self.assertEqual(self.requests, [])
