from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from Bio.PDB.MMCIF2Dict import MMCIF2Dict
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.secondary import _dssp_codes, _write_coordinate_file

REFERENCE_SEQUENCE = (
    "MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHFDLSHGSAQVKGHGKKVADALTNAVAHVDDMPNALSALSDL"
    "HAHKLRVDPVNFKLLSHCLLVTLAAHLPAEFTPAVHASLDKFLASVSTVLTSKYR"
)


class SecondaryApiTest(TestCase):
    def setUp(self):
        scratch = self.enterContext(TemporaryDirectory())
        self.database = Path(scratch) / "secondary.sqlite3"
        self.client = self.enterContext(TestClient(create_app(self.database)))

    def task_url(self, sequence: str) -> str:
        task = self.client.post("/api/v1/tasks", json={"sequence": sequence}).json()
        return f"/api/v1/tasks/{task['id']}"

    def test_reference_prediction_matches_exact_sequence_and_is_restored(self):
        url = f"{self.task_url(REFERENCE_SEQUENCE)}/secondary-structure"
        self.assertTrue(self.client.get(url).json()["reference_available"])
        self.assertIsNone(self.client.get(f"{url}/s4pred").json())
        response = self.client.post(f"{url}/s4pred")
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result["source"], "s4pred")
        self.assertEqual(result["accession"], "P69905")
        self.assertIsNone(result["artifact_id"])
        self.assertEqual("".join(row["amino_acid"] for row in result["residues"]), REFERENCE_SEQUENCE)
        self.assertEqual([row["task_position"] for row in result["residues"]], list(range(1, 143)))
        self.assertEqual(sum(row["state"] == "H" for row in result["residues"]), 104)
        self.assertTrue(all(row["dssp_code"] is None for row in result["residues"]))
        with TestClient(create_app(self.database)) as restarted:
            self.assertEqual(restarted.get(f"{url}/s4pred").json(), result)
            self.assertEqual(restarted.post(f"{url}/s4pred").json(), result)

    def test_artifact_ownership_and_unavailable_runtime(self):
        task = self.task_url("AG")
        other_task = self.task_url("AG")
        pdb = b"ATOM      1  CA  ALA A   1       1.000   1.000   1.000  1.00 88.40           C  \nEND\n"
        response = self.client.post(f"{task}/structures/upload", files={"file": ("one.pdb", pdb)})
        self.assertEqual(response.status_code, 201, response.text)
        artifact_id = response.json()["id"]
        endpoint = f"{task}/secondary-structure"
        outsider = f"{other_task}/secondary-structure/dssp/{artifact_id}"
        with patch("app.api.secondary.dssp_command", return_value=None):
            workspace = self.client.get(endpoint).json()
            self.assertFalse(workspace["reference_available"])
            self.assertIsNone(workspace["dssp_version"])
            self.assertEqual([option["id"] for option in workspace["artifacts"]], [artifact_id])
            self.assertEqual(self.client.get(outsider).status_code, 404)
            self.assertEqual(self.client.post(outsider).status_code, 404)
            response = self.client.post(f"{endpoint}/dssp/{artifact_id}")
            self.assertEqual(response.status_code, 503)
            self.assertIsNone(self.client.get(f"{endpoint}/dssp/{artifact_id}").json())
        self.assertEqual(self.client.post(f"{endpoint}/s4pred").status_code, 422)

    def test_dssp_mapping_preserves_author_chain_insertion_and_missing_residues(self):
        annotated = self.database.with_name("sample.cif")
        annotated.write_text("""data_sample
loop_
_dssp_struct_summary.label_asym_id
_dssp_struct_summary.label_seq_id
_dssp_struct_summary.label_comp_id
_dssp_struct_summary.secondary_structure
A 1 ALA G
A 2 GLY .
B 1 VAL B
#
loop_
_atom_site.label_asym_id
_atom_site.label_seq_id
_atom_site.label_comp_id
_atom_site.auth_asym_id
_atom_site.auth_seq_id
_atom_site.pdbx_PDB_ins_code
_atom_site.pdbx_PDB_model_num
A 1 ALA LongChain -1 ? 1
A 2 GLY LongChain 10 A 1
A 3 ARG LongChain 11 ? 1
B 1 VAL Other 42 . 1
A 1 ALA LongChain 99 ? 2
#
""", encoding="ascii")
        self.assertEqual(_dssp_codes(annotated), {
            ("LongChain", -1, "", "ALA"): "G",
            ("LongChain", 10, "A", "GLY"): "-",
            ("Other", 42, "", "VAL"): "B",
        })

    def test_dssp_input_uses_the_first_model_and_omits_modelcif_extensions(self):
        coordinate_file = self.database.with_name("coordinates.cif")
        _write_coordinate_file(coordinate_file, b"""data_model
_entry.id model
_ma_target_ref_db_details.seq_db_sequence_checksum 15E13666573BBBAE
loop_
_atom_site.id
_atom_site.auth_asym_id
_atom_site.Cartn_x
_atom_site.pdbx_PDB_model_num
1 A 12.345 7
2 B 13.125 7
3 C 99.000 9
#
""", "cif")
        saved = MMCIF2Dict(str(coordinate_file))
        self.assertEqual(saved["_atom_site.auth_asym_id"], ["A", "B"])
        self.assertEqual(saved["_atom_site.Cartn_x"], ["12.345", "13.125"])
        self.assertNotIn("_ma_target_ref_db_details.seq_db_sequence_checksum", saved)
