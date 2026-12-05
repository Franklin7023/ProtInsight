from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from uuid import UUID, uuid4
from zlib import compress

import httpx2
from fastapi.testclient import TestClient

from app.domain.secondary import SecondaryResidue, SecondaryResult
from app.domain.structure import PredictedError, StructureArtifact, StructureBundle, StructureResidue
from app.main import create_app
from app.services.annotation import AnnotationProvider
from app.services.structure import StructureProvider
from app.storage.tasks import TaskStore


class ReportApiTest(TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        path = folder / "reports.sqlite3"
        self.store = TaskStore(path)
        offline = httpx2.MockTransport(self.outbound)
        self.client = self.enterContext(TestClient(create_app(
            path, annotation_provider=AnnotationProvider(offline), structure_provider=StructureProvider(offline),
        )))

    def outbound(self, request):
        self.fail(f"Export unexpectedly called {request.url}")

    def task(self, **data):
        result = self.client.post("/api/v1/tasks", json={"sequence": "AG", **data})
        self.assertEqual(result.status_code, 201, result.text)
        return result.json()

    def test_partial_report_and_fasta_downloads_are_read_only(self):
        task = self.task(sequence="AC" * 31, name="中文报告", fasta_header="reference\r\n>multiline text")
        base = f"/api/v1/tasks/{task['id']}"
        response = self.client.get(f"{base}/report")
        self.assertEqual(response.status_code, 200, response.text)
        snapshot = response.json()
        self.assertIsNone(snapshot["sequence_analysis"])
        self.assertIsNone(snapshot["functional_annotation"])
        self.assertEqual(snapshot["structures"], [])
        self.assertIsNone(snapshot["localization_prediction"])

        pdf = self.client.get(f"{base}/report/pdf")
        self.assertEqual(pdf.headers["content-type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF-"))
        self.assertIn("attachment", pdf.headers["content-disposition"])
        fasta = self.client.get(f"{base}/report/fasta")
        self.assertEqual(fasta.text.splitlines(), [">reference >multiline text", "AC" * 30, "AC"])
        payload = self.client.get(f"{base}/report/json")
        self.assertIn("attachment", payload.headers["content-disposition"])
        self.assertEqual(payload.json()["task"]["sequence"], task["sequence"])
        self.assertIsNone(self.client.get(f"{base}/sequence-analysis").json())

    def test_report_keeps_confidence_sources_files_and_task_boundaries(self):
        task_id = UUID(self.task()["id"])
        other_id = self.task()["id"]
        base = f"/api/v1/tasks/{task_id}"
        self.assertEqual(self.client.post(f"{base}/sequence-analysis").status_code, 200)
        artifact = StructureArtifact(
            id=uuid4(), task_id=task_id, source="alphafold_db", label="AF-test", accession="P69905",
            version=6, created_at=datetime.now(UTC), formats=["pdb", "cif"], chain_count=1, atom_count=2,
            residues=[StructureResidue(chain="A", number=1, insertion_code="", name="ALA", task_position=1, plddt=90),
                      StructureResidue(chain="A", number=2, insertion_code="", name="GLY", task_position=2, plddt=50)],
            confidence_source="test pLDDT", pae_status="available",
        )
        matrix = [[0.0, 3.2], [4.2, 0.0]]
        compressed = compress(PredictedError(matrix=matrix, max_error=9, sequence_start=1).model_dump_json().encode())
        self.store.save_structure(StructureBundle(artifact, {"pdb": b"PDB bytes", "cif": b"CIF bytes"}, compressed))
        secondary = SecondaryResult(
            task_id=task_id, source="dssp", method_version="4.6.1", source_url="https://doi.org/10.1002/pro.70208",
            retrieved_at=datetime.now(UTC), artifact_id=artifact.id,
            residues=[SecondaryResidue(amino_acid="A", state="H"), SecondaryResidue(amino_acid="G")],
        )
        self.store.save_secondary(f"dssp:{artifact.id}", secondary)

        report = self.client.get(f"{base}/report/json").json()
        self.assertEqual(report["sequence_analysis"]["length"], 2)
        output, = report["structures"]
        self.assertEqual(output["plddt"]["mean"], 70)
        self.assertEqual([band["count"] for band in output["plddt"]["bands"]], [1, 0, 1, 0])
        self.assertEqual(output["pae"]["interval_means"], matrix)
        self.assertEqual(self.client.get(output["pae"]["matrix_url"]).json()["matrix"], matrix)
        self.assertEqual(self.client.get(f"{base}/structures/{artifact.id}/files/cif").content, b"CIF bytes")
        self.assertEqual(report["secondary_structures"][0]["counts"], {"H": 1, "E": 0, "C": 0})
        self.assertEqual(report["secondary_structures"][0]["unassigned"], 1)
        self.assertEqual(self.client.get(f"/api/v1/tasks/{other_id}/report").json()["structures"], [])
        self.assertEqual(self.client.get(f"/api/v1/tasks/{other_id}/structures/{artifact.id}/files/pdb").status_code, 404)
