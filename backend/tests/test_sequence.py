from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import create_app


class SequenceApiTest(TestCase):
    def setUp(self):
        temp_dir = TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.database = Path(temp_dir.name) / "test.sqlite3"
        self.client = self.enterContext(TestClient(create_app(self.database)))

    def test_fasta_upload_keeps_title_identifier_and_normalized_sequence(self):
        response = self.client.post(
            "/api/v1/tasks/fasta",
            files={"file": ("sample.fa", b"\xef\xbb\xbf>sample Reference\r\naa f\r\nwy\r\n", "text/plain")},
        )
        self.assertEqual(response.status_code, 201)
        task = response.json()
        self.assertEqual(task["name"], "sample")
        self.assertEqual(task["fasta_id"], "sample")
        self.assertEqual(task["fasta_header"], "sample Reference")
        self.assertEqual(task["sequence"], "AAFWY")
        self.assertEqual(self.client.get(response.headers["Location"]).json(), task)

    def test_fasta_input_errors(self):
        cases = (
            (b"AAFWY", 422, "fasta_header"),
            (b">\nAAFWY", 422, "fasta_identifier"),
            (b">sample", 422, "string_too_short"),
            (b">one\nAC\n>two\nDE", 422, "fasta_multiple_records"),
            (b">sample\nAA X W Y", 422, "invalid_amino_acid"),
            (b">sample\n\xff", 422, "fasta_encoding"),
            (b">sample\n" + b"A" * 1_048_576, 413, "fasta_too_large"),
        )
        for content, status_code, error_type in cases:
            with self.subTest(error_type=error_type):
                response = self.client.post("/api/v1/tasks/fasta", files={"file": ("sample.fa", content)})
                self.assertEqual(response.status_code, status_code)
                detail = response.json()["detail"][0]
                self.assertEqual(detail["type"], error_type)
                if error_type == "invalid_amino_acid":
                    self.assertEqual(detail["ctx"]["position"], 3)

    def test_analysis_values_and_persistence(self):
        created = self.client.post("/api/v1/tasks", json={"sequence": " aa f\nwy "}).json()
        url = f"/api/v1/tasks/{created['id']}/sequence-analysis"
        self.assertIsNone(self.client.get(url).json())
        response = self.client.post(url)
        self.assertEqual(response.status_code, 200)
        result = response.json()
        composition = {item["residue"]: item for item in result["composition"]}
        self.assertEqual(len(composition), 20)
        self.assertEqual(result["length"], 5)
        self.assertEqual(composition["A"], {"residue": "A", "count": 2, "percentage": 40.0})
        self.assertEqual(composition["C"]["count"], 0)
        self.assertAlmostEqual(sum(item["percentage"] for item in composition.values()), 100.0)
        self.assertAlmostEqual(result["aromaticity_percentage"], 60.0)
        self.assertAlmostEqual(result["molecular_weight_da"], 656.728, places=3)
        self.assertAlmostEqual(result["gravy"], 0.84)
        self.assertTrue(result["biopython_version"])
        self.assertEqual(result["sequence_hash"], created["sequence_hash"])
        self.assertEqual(self.client.post(url).json(), result)

        with TestClient(create_app(self.database)) as restarted:
            self.assertEqual(restarted.get(url).json(), result)

    def test_simultaneous_analysis_requests_save_one_result(self):
        created = self.client.post("/api/v1/tasks", json={"sequence": "M"}).json()
        url = f"/api/v1/tasks/{created['id']}/sequence-analysis"
        with ThreadPoolExecutor(max_workers=2) as executor:
            first, second = executor.map(self.client.post, (url, url))

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.json(), first.json())
        self.assertEqual(first.json()["length"], 1)
        self.assertEqual(first.json()["instability_index"], 0.0)

    def test_analysis_requires_existing_task(self):
        url = f"/api/v1/tasks/{uuid4()}/sequence-analysis"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url).status_code, 404)
