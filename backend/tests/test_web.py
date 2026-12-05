from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from fastapi.testclient import TestClient

from app.main import create_app


class ProductionWebTest(TestCase):
    def test_client_routes_assets_and_api_share_a_production_origin(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        web = root / "dist"
        assets = web / "assets"
        assets.mkdir(parents=True)
        (assets / "entry-example.js").write_text("export {};", encoding="utf-8")
        index = '<script type="module" src="/assets/entry-example.js"></script>'
        (web / "index.html").write_text(index, encoding="utf-8")
        (web / "third-party-licenses.md").write_text("# Bundled licenses", encoding="utf-8")
        with TestClient(create_app(root / "test.sqlite3", web_root=web)) as client:
            self.assertEqual(client.get("/api/health").json(), {"status": "ok"})
            task = client.post("/api/v1/tasks", json={"sequence": "ACDEF"}).json()
            page = client.get(f"/report?task={task['id']}")
            self.assertEqual(page.text, index)
            self.assertEqual(page.headers["cache-control"], "no-cache")
            self.assertEqual(client.head("/structure").status_code, 200)
            script = client.get("/assets/entry-example.js")
            self.assertEqual(script.text, "export {};")
            self.assertIn("immutable", script.headers["cache-control"])
            cached = client.get("/assets/entry-example.js", headers={"If-None-Match": script.headers["etag"]})
            self.assertEqual(cached.status_code, 304)
            self.assertIn("immutable", cached.headers["cache-control"])
            self.assertEqual(client.get("/third-party-licenses.md").text, "# Bundled licenses")
            self.assertEqual(client.get("/assets/missing.js").status_code, 404)
            self.assertEqual(client.get("/api/v1/missing").status_code, 404)
            self.assertEqual(client.get(f"/api/v1/tasks/{task['id']}/report").json()["task"]["sequence"], "ACDEF")
