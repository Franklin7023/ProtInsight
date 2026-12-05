"""Verify the built application over HTTP using an isolated database."""

import argparse
import gzip
import json
import re
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "backend" / "app" / "reference" / "P69905.s4pred.ss2"
COORDINATES = ROOT / "scripts" / "fixtures" / "AF-P69905-F1-model_v6.pdb.gz"


def check(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def verify(base: str) -> None:
    def request(path, *, method="GET", body=None, content_type=None, timeout=38):
        headers = {"Content-Type": content_type} if content_type else {}
        with urlopen(Request(base + path, data=body, headers=headers, method=method), timeout=timeout) as response:
            return response.read(), response.headers

    deadline = time.monotonic() + 60
    while True:
        try:
            health, _ = request("/api/health", timeout=2)
            check(json.loads(health)["status"] == "ok", "API health check failed")
            break
        except (URLError, ConnectionError, TimeoutError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(1)

    html, headers = request("/report")
    asset = re.search(rb'(/assets/[^" ]+\.js)"', html)
    check(asset is not None and headers.get("Cache-Control") == "no-cache", "Built report route did not serve the SPA entry")
    _, cached = request(asset[1].decode(), method="HEAD")
    check("immutable" in cached.get("Cache-Control", ""), "Versioned asset lacks its cache header")
    notices, _ = request("/third-party-licenses.md")
    check(b"react" in notices.lower() and b"license" in notices.lower(), "Bundled frontend licenses are missing")
    try:
        request("/api/nonexistent")
    except HTTPError as exc:
        check(exc.code == 404 and exc.headers.get_content_type() == "application/json", "Unexpected missing API response")
    else:
        raise RuntimeError("SPA fallback swallowed a missing API route")

    sequence = "".join(line.split()[1] for line in REFERENCE.read_text().splitlines() if line and not line.startswith("#"))
    created, _ = request("/api/v1/tasks", method="POST", content_type="application/json",
                         body=json.dumps({"sequence": sequence, "name": "P69905 验证任务"}).encode())
    task = f"/api/v1/tasks/{json.loads(created)['id']}"
    request(f"{task}/sequence-analysis", method="POST")
    request(f"{task}/secondary-structure/s4pred", method="POST")

    boundary = uuid4().hex
    pdb = gzip.decompress(COORDINATES.read_bytes())
    multipart = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="P69905.pdb"\r\n'
                 'Content-Type: chemical/x-pdb\r\n\r\n').encode() + pdb + f"\r\n--{boundary}--\r\n".encode()
    uploaded, _ = request(f"{task}/structures/upload", method="POST", content_type=f"multipart/form-data; boundary={boundary}",
                          body=multipart)
    artifact = json.loads(uploaded)["id"]
    try:
        dssp_bytes, _ = request(f"{task}/secondary-structure/dssp/{artifact}", method="POST")
    except HTTPError as exc:
        raise RuntimeError(f"DSSP request failed ({exc.code}): {exc.read(1024).decode(errors='replace')}") from exc
    dssp = json.loads(dssp_bytes)
    check(dssp["source"] == "dssp" and sum(bool(row["state"]) for row in dssp["residues"]) == len(sequence),
          "DSSP did not classify the complete public reference structure")

    json_bytes, _ = request(f"{task}/report/json")
    report = json.loads(json_bytes)
    check(report["sequence_analysis"]["length"] == len(sequence), "Report lost saved sequence metrics")
    check({entry["result"]["source"] for entry in report["secondary_structures"]} == {"s4pred", "dssp"},
          "Report mixed or lost secondary structure sources")
    check(report["structures"][0]["plddt"] is None, "An uploaded model was labeled as having pLDDT")
    pdf, _ = request(f"{task}/report/pdf")
    fasta, _ = request(f"{task}/report/fasta")
    downloaded, _ = request(f"{task}/structures/{artifact}/files/pdb")
    check(pdf.startswith(b"%PDF-") and len(pdf) > 1000, "Invalid PDF report")
    check("".join(fasta.decode().splitlines()[1:]) == sequence, "FASTA download altered the sequence")
    check(downloaded == pdb, "PDB download differs from the uploaded bytes")
    print("Production smoke passed: SPA, API, sequence, S4PRED, DSSP, structure and report downloads")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url", help="Local base URL of a fresh app with an isolated database")
    verify(parser.parse_args().base_url.rstrip("/"))
