from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import create_app


class TaskApiTest(TestCase):
    def setUp(self):
        temp_dir = TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.database = Path(temp_dir.name) / "data" / "test.sqlite3"

    def test_task_is_restored_by_a_new_application_instance(self):
        with TestClient(create_app(self.database)) as client:
            self.assertEqual(client.get("/api/health").json(), {"status": "ok"})
            response = client.post(
                "/api/v1/tasks",
                json={"sequence": " acD\neF ", "name": " Example ", "organism": "  "},
            )
            self.assertEqual(response.status_code, 201)
            task = response.json()
            task_location = response.headers["Location"]
            self.assertEqual(task_location, f"/api/v1/tasks/{task['id']}")
            self.assertEqual(task["sequence"], "ACDEF")
            self.assertEqual(task["sequence_hash"], sha256(b"ACDEF").hexdigest())
            self.assertEqual(task["name"], "Example")
            self.assertIsNone(task["organism"])

        with TestClient(create_app(self.database)) as client:
            restored = client.get(task_location)
            self.assertEqual(restored.status_code, 200)
            self.assertEqual(restored.json(), task)

    def test_rejects_invalid_or_oversize_sequences(self):
        with TestClient(create_app(self.database)) as client:
            for sequence in ("", " \r\n ", "ACXDEF", "ACßDEF", ">sample\nACDEF", "A" * 10001):
                with self.subTest(sequence=sequence[:25]):
                    response = client.post("/api/v1/tasks", json={"sequence": sequence})
                    self.assertEqual(response.status_code, 422)

    def test_reports_unknown_task(self):
        with TestClient(create_app(self.database)) as client:
            response = client.get(f"/api/v1/tasks/{uuid4()}")
            self.assertEqual(response.status_code, 404)
