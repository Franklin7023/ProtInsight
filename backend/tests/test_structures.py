from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import httpx2
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.structure import StructureProvider

TWO_RESIDUES = (
    b"ATOM      1  CA  ALA A   1       1.000   1.000   1.000  1.00 88.40           C  \n"
    b"ATOM      2  CA  GLY A   2       4.000   2.000   1.000  1.00 33.20           C  \n"
    b"END\n"
)
MODEL = {
    "entryId": "AF-P69905-F1",
    "latestVersion": 6,
    "uniprotSequence": "AG",
    "sequence": "AG",
    "uniprotStart": 1,
    "uniprotEnd": 2,
    "pdbUrl": "https://alphafold.ebi.ac.uk/files/model.pdb",
    "plddtDocUrl": "https://alphafold.ebi.ac.uk/files/confidence.json",
    "paeDocUrl": "https://alphafold.ebi.ac.uk/files/pae.json",
}


class StructureApiTest(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.database = Path(temp.name) / "test.sqlite3"
        self.outbound = []
        provider = StructureProvider(httpx2.MockTransport(self.respond))
        self.client = self.enterContext(TestClient(create_app(self.database, structure_provider=provider)))

    def respond(self, request):
        self.outbound.append((request.method, request.url.path))
        if request.url.path == "/api/prediction/P69905":
            return httpx2.Response(200, json=[MODEL])
        if request.url.path == "/files/model.pdb":
            return httpx2.Response(200, content=TWO_RESIDUES)
        if request.url.path == "/files/confidence.json":
            return httpx2.Response(200, json={"residueNumber": [1, 2], "confidenceScore": [99.1, 75.0]})
        if request.url.path == "/files/pae.json":
            return httpx2.Response(200, json=[{
                "predicted_aligned_error": [[0, 1], [2, 0]], "max_predicted_aligned_error": 30,
            }])
        raise AssertionError(f"Unexpected provider request: {request.url}")

    def task(self, sequence="AG"):
        task = self.client.post("/api/v1/tasks", json={"sequence": sequence}).json()
        return f"/api/v1/tasks/{task['id']}/structures"

    def test_upload_preserves_bytes_and_does_not_interpret_b_factors(self):
        url = self.task()
        response = self.client.post(f"{url}/upload", files={"file": ("sample.pdb", TWO_RESIDUES)})
        self.assertEqual(response.status_code, 201, response.text)
        artifact = response.json()
        self.assertEqual(artifact["source"], "upload")
        self.assertEqual(artifact["formats"], ["pdb"])
        self.assertIsNone(artifact["confidence_source"])
        self.assertEqual([item["task_position"] for item in artifact["residues"]], [1, 2])
        self.assertTrue(all(item["plddt"] is None for item in artifact["residues"]))
        download = self.client.get(f"{url}/{artifact['id']}/files/pdb")
        self.assertEqual(download.content, TWO_RESIDUES)
        self.assertEqual(self.client.get(f"{self.task()}/{artifact['id']}/files/pdb").status_code, 404)
        self.assertEqual(self.client.get(f"{url}/{artifact['id']}/pae").status_code, 404)
        self.assertEqual(self.outbound, [])

    def test_alphafold_persists_independent_confidence_and_coordinates(self):
        url = self.task()
        response = self.client.post(f"{url}/alphafold", json={"accession": "P69905"})
        self.assertEqual(response.status_code, 201, response.text)
        artifact = response.json()
        self.assertEqual(artifact["source"], "alphafold_db")
        self.assertEqual(artifact["version"], 6)
        self.assertEqual([item["plddt"] for item in artifact["residues"]], [99.1, 75.0])
        with TestClient(create_app(self.database)) as restarted:
            self.assertEqual(restarted.get(url).json()["artifacts"], [artifact])
            self.assertEqual(
                restarted.get(f"{url}/{artifact['id']}/pae").json(),
                {"matrix": [[0, 1], [2, 0]], "max_error": 30, "sequence_start": 1},
            )

    def test_mismatched_alphafold_record_does_not_fetch_files(self):
        url = self.task("GG")
        response = self.client.post(f"{url}/alphafold", json={"accession": "P69905"})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.outbound, [("GET", "/api/prediction/P69905")])
        self.assertEqual(self.client.get(url).json()["artifacts"], [])

    def test_reference_endpoint_rejects_non_reference_without_outbound_requests(self):
        url = self.task()
        response = self.client.post(f"{url}/esmfold")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"][0]["type"], "structure_reference_only")
        self.assertEqual(self.outbound, [])
        self.assertIsNone(self.client.get(url).json()["prediction"])
