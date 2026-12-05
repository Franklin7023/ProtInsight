import os
import shutil
import subprocess
from datetime import UTC, datetime
from functools import lru_cache
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

from Bio.Data.PDBData import protein_letters_3to1_extended
from Bio.PDB import MMCIFIO
from Bio.PDB.MMCIF2Dict import MMCIF2Dict

from app.domain.secondary import SecondaryClass, SecondaryResidue, SecondaryResult
from app.domain.structure import StructureArtifact, StructureFormat
from app.domain.tasks import AnalysisTask
from app.services.structure import REFERENCE_ACCESSION, REFERENCE_DIGEST

S4PRED_REFERENCE = Path(__file__).resolve().parents[1] / "reference" / "P69905.s4pred.ss2"
LOCAL_DSSP_PREFIX = Path(__file__).resolve().parents[2] / "data" / "dssp"
DSSP_CLASSES: dict[str, SecondaryClass] = {
    "H": "H", "G": "H", "I": "H", "E": "E", "B": "E",
    "T": "C", "S": "C", "P": "C", "-": "C",
}
DSSP_URL = "https://doi.org/10.1002/pro.70208"
CIF_COORDINATE_CATEGORIES = (
    "_entry.", "_entity.", "_entity_poly.", "_entity_poly_seq.", "_struct_asym.",
    "_pdbx_poly_seq_scheme.", "_chem_comp.", "_atom_site.",
)


class SecondaryError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code


@lru_cache(maxsize=1)
def _reference_rows() -> tuple[tuple[str, SecondaryClass, float], ...]:
    rows = []
    for line in S4PRED_REFERENCE.read_text(encoding="ascii").splitlines():
        if not line or line.startswith("#"):
            continue
        position, aa, state, coil, helix, strand = line.split()
        if int(position) != len(rows) + 1:
            raise ValueError("Invalid S4PRED reference positions")
        score = {"C": float(coil), "H": float(helix), "E": float(strand)}[state]
        if not 0 <= score <= 1:
            raise ValueError("Invalid S4PRED reference score")
        rows.append((aa, state, score))
    if sha256("".join(row[0] for row in rows).encode("ascii")).hexdigest() != REFERENCE_DIGEST:
        raise ValueError("Invalid S4PRED reference sequence")
    return tuple(rows)


def reference_available(task: AnalysisTask) -> bool:
    return task.sequence_hash == REFERENCE_DIGEST


def reference_prediction(task: AnalysisTask) -> SecondaryResult:
    if not reference_available(task):
        raise SecondaryError(422, "secondary_reference_only", "The sequence must match UniProt P69905.")
    try:
        rows = _reference_rows()
    except (OSError, ValueError, KeyError) as exc:
        raise SecondaryError(503, "secondary_reference_unavailable", "S4PRED reference data is unavailable.") from exc
    return SecondaryResult(
        task_id=task.id, source="s4pred", method_version="1.2.4", accession=REFERENCE_ACCESSION,
        source_url="https://doi.org/10.1093/bioinformatics/btab491", retrieved_at=datetime.now(UTC),
        residues=[SecondaryResidue(amino_acid=aa, state=state, prediction_score=score, task_position=position)
                  for position, (aa, state, score) in enumerate(rows, start=1)],
    )


class DsspCommand(NamedTuple):
    executable: str
    version: str


@lru_cache(maxsize=4)
def _dssp_version(executable: str) -> str | None:
    completed = subprocess.run([executable, "--version"], capture_output=True, check=True, timeout=5, text=True)
    version = completed.stdout.strip().split()[-1:]
    if version and version[0].startswith("4."):
        return version[0]
    return None


def dssp_command() -> DsspCommand | None:
    configured = os.environ.get("PROTINSIGHT_MKDSSP")
    local = LOCAL_DSSP_PREFIX / ("Library/bin/mkdssp.exe" if os.name == "nt" else "bin/mkdssp")
    executable = shutil.which(configured or (str(local) if local.is_file() else "mkdssp"))
    if executable is None:
        return None
    try:
        version = _dssp_version(executable)
    except (OSError, subprocess.SubprocessError):
        return None
    return DsspCommand(executable, version) if version else None


def _dssp_environment(executable: str) -> dict[str, str]:
    environment = os.environ.copy()
    bin_path = Path(executable).parent
    if os.name == "nt" and bin_path.parts[-2:] == ("Library", "bin"):
        data_path = bin_path.parents[1] / "share" / "libcifpp"
        if (data_path / "components.cif").is_file():
            environment["LIBCIFPP_DATA_DIR"] = str(data_path)
    return environment


def _write_coordinate_file(path: Path, data: bytes, kind: StructureFormat) -> None:
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    if kind == "pdb":
        header = b"HEADER    PROTINSIGHT                             01-JAN-00\n"
        path.write_bytes(data if data.startswith(b"HEADER") else header + data)
        return

    # DSSP reads the coordinate and residue tables using the PDBx dictionary.
    cif = MMCIF2Dict(StringIO(data.decode("utf-8")))
    coordinates = {key: value for key, value in cif.items() if key == "data_" or key.startswith(CIF_COORDINATE_CATEGORIES)}
    model_numbers = coordinates.get("_atom_site.pdbx_PDB_model_num")
    if model_numbers:
        first_model = model_numbers[0]
        for key, values in coordinates.items():
            if key.startswith("_atom_site."):
                coordinates[key] = [value for value, model in zip(values, model_numbers, strict=True) if model == first_model]
    writer = MMCIFIO()
    writer.set_dict(coordinates)
    writer.save(str(path))


def _dssp_codes(output: Path) -> dict[tuple[str, int, str, str], str]:
    cif = MMCIF2Dict(str(output))
    summary = "_dssp_struct_summary."
    labels = {}
    for chain, number, name, code in zip(
        cif.get(summary + "label_asym_id", []), cif.get(summary + "label_seq_id", []),
        cif.get(summary + "label_comp_id", []), cif.get(summary + "secondary_structure", []), strict=True,
    ):
        labels[chain, number, name] = "-" if code in (".", "", "-") else code

    atom = "_atom_site."
    count = len(cif[atom + "label_asym_id"])
    model_numbers = cif.get(atom + "pdbx_PDB_model_num", ["1"] * count)
    auth_chains = cif.get(atom + "auth_asym_id", cif[atom + "label_asym_id"])
    auth_numbers = cif.get(atom + "auth_seq_id", cif[atom + "label_seq_id"])
    insertion_codes = cif.get(atom + "pdbx_PDB_ins_code", ["?"] * count)
    return {
        (auth_chain.strip(), int(auth_number), "" if insertion in (".", "?") else insertion.strip(), name):
        labels[chain, number, name]
        for chain, number, name, auth_chain, auth_number, insertion, model in zip(
            cif[atom + "label_asym_id"], cif[atom + "label_seq_id"], cif[atom + "label_comp_id"],
            auth_chains, auth_numbers, insertion_codes, model_numbers, strict=True,
        )
        if model == model_numbers[0] and auth_number not in (".", "?") and (chain, number, name) in labels
    }


def coordinate_assignment(
    artifact: StructureArtifact, data: bytes, kind: StructureFormat, command: DsspCommand,
) -> SecondaryResult:
    with TemporaryDirectory(prefix="protinsight-dssp-") as directory:
        source = Path(directory) / f"input.{kind}"
        output = Path(directory) / "annotated.cif"
        try:
            _write_coordinate_file(source, data, kind)
            subprocess.run(
                [command.executable, "--output-format=mmcif", str(source), str(output)],
                capture_output=True, check=True, timeout=30, env=_dssp_environment(command.executable),
            )
            codes = _dssp_codes(output)
        except subprocess.TimeoutExpired as exc:
            raise SecondaryError(504, "dssp_timeout", "DSSP did not finish within 30 seconds.") from exc
        except (OSError, subprocess.CalledProcessError, KeyError, ValueError) as exc:
            raise SecondaryError(422, "dssp_assignment_failed", "DSSP could not read the protein backbone.") from exc

    residues = []
    for residue in artifact.residues:
        code = codes.get((residue.chain, residue.number, residue.insertion_code, residue.name))
        residues.append(SecondaryResidue(
            amino_acid=protein_letters_3to1_extended[residue.name],
            state=DSSP_CLASSES.get(code) if code is not None else None,
            task_position=residue.task_position, chain=residue.chain, number=residue.number,
            insertion_code=residue.insertion_code, dssp_code=code,
        ))
    if not any(residue.state for residue in residues):
        raise SecondaryError(422, "dssp_no_assignments", "DSSP found no assignable backbone residues.")
    return SecondaryResult(
        task_id=artifact.task_id, source="dssp", method_version=command.version, source_url=DSSP_URL,
        accession=artifact.accession, artifact_id=artifact.id, retrieved_at=datetime.now(UTC), residues=residues,
    )
