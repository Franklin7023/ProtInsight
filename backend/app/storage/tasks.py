import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from app.domain.annotation import FunctionalAnnotation
from app.domain.localization import LocalizationAnnotation
from app.domain.secondary import SecondaryResult
from app.domain.sequence import SequenceAnalysis
from app.domain.structure import PredictionJob, StructureArtifact, StructureBundle
from app.domain.tasks import AnalysisTask


@dataclass
class StoredReportAnalyses:
    sequence: SequenceAnalysis | None
    annotation: FunctionalAnnotation | None
    structures: list[tuple[StructureArtifact, bytes | None]]
    secondary: list[SecondaryResult]
    localization: LocalizationAnnotation | None


class TaskStore:
    def __init__(self, database_path: Path):
        self.database_path = database_path

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection, connection:
            connection.execute("PRAGMA journal_mode = WAL").fetchone()
            connection.execute("""
                CREATE TABLE IF NOT EXISTS analysis_tasks (
                    id TEXT PRIMARY KEY NOT NULL,
                    sequence TEXT NOT NULL,
                    sequence_hash TEXT NOT NULL,
                    name TEXT,
                    fasta_header TEXT,
                    accession TEXT,
                    organism TEXT,
                    created_at TEXT NOT NULL
                )
                """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS functional_annotations (
                    task_id TEXT PRIMARY KEY NOT NULL REFERENCES analysis_tasks(id),
                    result_json TEXT NOT NULL
                )
                """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS sequence_analyses (
                    task_id TEXT PRIMARY KEY NOT NULL REFERENCES analysis_tasks(id),
                    result_json TEXT NOT NULL
                )
                """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS structure_artifacts (
                    id TEXT PRIMARY KEY NOT NULL,
                    task_id TEXT NOT NULL REFERENCES analysis_tasks(id),
                    created_at TEXT NOT NULL,
                    metadata TEXT NOT NULL,
                    pdb BLOB,
                    cif BLOB,
                    pae BLOB
                )
                """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS structures_by_task
                ON structure_artifacts(task_id, created_at DESC)
                """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS structure_predictions (
                    id TEXT PRIMARY KEY NOT NULL,
                    task_id TEXT NOT NULL REFERENCES analysis_tasks(id),
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    artifact_id TEXT REFERENCES structure_artifacts(id),
                    error TEXT
                )
                """)
            connection.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS one_reference_prediction
                ON structure_predictions(task_id)
                WHERE status IN ('queued', 'running', 'succeeded')
                """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS secondary_structures (
                    task_id TEXT NOT NULL REFERENCES analysis_tasks(id),
                    source_key TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    PRIMARY KEY (task_id, source_key)
                )
                """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS localization_annotations (
                    task_id TEXT PRIMARY KEY NOT NULL REFERENCES analysis_tasks(id),
                    result_json TEXT NOT NULL
                )
                """)

    def check(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute("SELECT 1 FROM analysis_tasks LIMIT 1").fetchone()

    def save(self, task: AnalysisTask) -> None:
        with closing(self._connect()) as connection, connection:
            connection.execute(
                """
                INSERT INTO analysis_tasks (
                    id, sequence, sequence_hash, name,
                    fasta_header, accession, organism, created_at
                ) VALUES (
                    :id, :sequence, :sequence_hash, :name,
                    :fasta_header, :accession, :organism, :created_at
                )
                """,
                task.model_dump(mode="json", exclude={"fasta_id"}),
            )

    def get(self, task_id: UUID) -> AnalysisTask | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                SELECT id, sequence, sequence_hash, name,
                       fasta_header, accession, organism, created_at
                FROM analysis_tasks
                WHERE id = ?
                """,
                (str(task_id),),
            ).fetchone()

        return AnalysisTask.model_validate(dict(row)) if row is not None else None

    def get_sequence_analysis(self, task_id: UUID) -> SequenceAnalysis | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT result_json FROM sequence_analyses WHERE task_id = ?",
                (str(task_id),),
            ).fetchone()
        return SequenceAnalysis.model_validate_json(row["result_json"]) if row else None

    def save_sequence_analysis(self, analysis: SequenceAnalysis) -> SequenceAnalysis:
        with closing(self._connect()) as connection, connection:
            connection.execute(
                """
                INSERT INTO sequence_analyses (task_id, result_json)
                VALUES (?, ?)
                ON CONFLICT(task_id) DO NOTHING
                """,
                (str(analysis.task_id), analysis.model_dump_json()),
            )
            stored = connection.execute(
                "SELECT result_json FROM sequence_analyses WHERE task_id = ?",
                (str(analysis.task_id),),
            ).fetchone()
            return SequenceAnalysis.model_validate_json(stored["result_json"])

    def get_functional_annotation(self, task_id: UUID) -> FunctionalAnnotation | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT result_json FROM functional_annotations WHERE task_id = ?",
                (str(task_id),),
            ).fetchone()
        return FunctionalAnnotation.model_validate_json(row["result_json"]) if row else None

    def save_functional_annotation(self, annotation: FunctionalAnnotation) -> None:
        with closing(self._connect()) as connection, connection:
            connection.execute(
                """
                INSERT INTO functional_annotations (task_id, result_json)
                VALUES (?, ?)
                ON CONFLICT(task_id) DO UPDATE SET result_json = excluded.result_json
                """,
                (str(annotation.task_id), annotation.model_dump_json()),
            )

    def get_localization_annotation(self, task_id: UUID) -> LocalizationAnnotation | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT result_json FROM localization_annotations WHERE task_id = ?", (str(task_id),),
            ).fetchone()
        return LocalizationAnnotation.model_validate_json(row["result_json"]) if row else None

    def save_localization_annotation(self, annotation: LocalizationAnnotation) -> None:
        with closing(self._connect()) as connection, connection:
            connection.execute(
                """
                INSERT INTO localization_annotations (task_id, result_json) VALUES (?, ?)
                ON CONFLICT(task_id) DO UPDATE SET result_json = excluded.result_json
                """,
                (str(annotation.task_id), annotation.model_dump_json()),
            )

    def get_secondary(self, task_id: UUID, source_key: str) -> SecondaryResult | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT result_json FROM secondary_structures WHERE task_id = ? AND source_key = ?",
                (str(task_id), source_key),
            ).fetchone()
        return SecondaryResult.model_validate_json(row["result_json"]) if row else None

    def save_secondary(self, source_key: str, result: SecondaryResult) -> SecondaryResult:
        with closing(self._connect()) as connection, connection:
            row = connection.execute(
                """
                INSERT INTO secondary_structures (task_id, source_key, result_json)
                VALUES (?, ?, ?) ON CONFLICT (task_id, source_key) DO NOTHING
                RETURNING result_json
                """,
                (str(result.task_id), source_key, result.model_dump_json()),
            ).fetchone()
            if row is None:
                row = connection.execute(
                    "SELECT result_json FROM secondary_structures WHERE task_id = ? AND source_key = ?",
                    (str(result.task_id), source_key),
                ).fetchone()
        return SecondaryResult.model_validate_json(row["result_json"])

    def get_structure(self, task_id: UUID, artifact_id: UUID) -> StructureArtifact | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT metadata FROM structure_artifacts WHERE task_id = ? AND id = ?",
                (str(task_id), str(artifact_id)),
            ).fetchone()
        return StructureArtifact.model_validate_json(row["metadata"]) if row else None

    def report_analyses(self, task_id: UUID) -> StoredReportAnalyses:
        params = (str(task_id),)
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN")
            overview = connection.execute(
                """
                SELECT s.result_json AS sequence, f.result_json AS annotation, l.result_json AS localization
                FROM analysis_tasks AS t
                LEFT JOIN sequence_analyses AS s ON s.task_id = t.id
                LEFT JOIN functional_annotations AS f ON f.task_id = t.id
                LEFT JOIN localization_annotations AS l ON l.task_id = t.id
                WHERE t.id = ?
                """,
                params,
            ).fetchone()
            structures = connection.execute(
                "SELECT metadata, pae FROM structure_artifacts WHERE task_id = ? ORDER BY created_at DESC",
                params,
            ).fetchall()
            secondary = connection.execute(
                "SELECT result_json FROM secondary_structures WHERE task_id = ? ORDER BY source_key DESC", params,
            ).fetchall()
        return StoredReportAnalyses(
            sequence=SequenceAnalysis.model_validate_json(overview["sequence"]) if overview["sequence"] else None,
            annotation=FunctionalAnnotation.model_validate_json(overview["annotation"]) if overview["annotation"] else None,
            localization=LocalizationAnnotation.model_validate_json(overview["localization"]) if overview["localization"] else None,
            structures=[(StructureArtifact.model_validate_json(row["metadata"]), row["pae"]) for row in structures],
            secondary=[SecondaryResult.model_validate_json(row["result_json"]) for row in secondary],
        )

    def list_structures(self, task_id: UUID) -> list[StructureArtifact]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT metadata FROM structure_artifacts WHERE task_id = ? ORDER BY created_at DESC",
                (str(task_id),),
            ).fetchall()
        return [StructureArtifact.model_validate_json(row["metadata"]) for row in rows]

    def structure_file(self, task_id: UUID, artifact_id: UUID, kind: str) -> bytes | None:
        if kind not in ("pdb", "cif", "pae"):
            raise ValueError("Unsupported file kind")
        with closing(self._connect()) as connection:
            row = connection.execute(
                f"SELECT {kind} FROM structure_artifacts WHERE task_id = ? AND id = ?",
                (str(task_id), str(artifact_id)),
            ).fetchone()
        return row[kind] if row else None

    def save_structure(self, bundle: StructureBundle, job_id: UUID | None = None) -> None:
        artifact = bundle.artifact
        with closing(self._connect()) as connection, connection:
            if job_id is not None:
                connection.execute("BEGIN IMMEDIATE")
                job = connection.execute(
                    "SELECT status FROM structure_predictions WHERE id = ? AND task_id = ?",
                    (str(job_id), str(artifact.task_id)),
                ).fetchone()
                if job is None or job["status"] != "running":
                    return

            connection.execute(
                "INSERT INTO structure_artifacts VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    str(artifact.id), str(artifact.task_id), artifact.created_at.isoformat(),
                    artifact.model_dump_json(), bundle.files.get("pdb"), bundle.files.get("cif"), bundle.pae,
                ),
            )
            if job_id is not None:
                connection.execute(
                    "UPDATE structure_predictions SET status = 'succeeded', artifact_id = ? WHERE id = ?",
                    (str(artifact.id), str(job_id)),
                )

    def _expire_predictions(self, connection: sqlite3.Connection, task_id: UUID) -> None:
        cutoff = (datetime.now(UTC) - timedelta(minutes=3)).isoformat()
        connection.execute(
            """
            UPDATE structure_predictions SET status = 'failed', error = 'prediction_interrupted'
            WHERE task_id = ? AND status IN ('queued', 'running') AND created_at < ?
            """,
            (str(task_id), cutoff),
        )

    def prepare_prediction(self, task_id: UUID) -> tuple[PredictionJob, bool]:
        candidate = PredictionJob(id=uuid4(), task_id=task_id, status="queued", created_at=datetime.now(UTC))
        with closing(self._connect()) as connection, connection:
            self._expire_predictions(connection, task_id)
            inserted = connection.execute(
                """
                INSERT INTO structure_predictions (id, task_id, status, created_at)
                VALUES (?, ?, 'queued', ?) ON CONFLICT DO NOTHING
                """,
                (str(candidate.id), str(task_id), candidate.created_at.isoformat()),
            )
            if inserted.rowcount:
                return candidate, True
            row = connection.execute(
                "SELECT * FROM structure_predictions WHERE task_id = ? AND status IN ('queued', 'running', 'succeeded')",
                (str(task_id),),
            ).fetchone()
        return PredictionJob.model_validate(dict(row)), False

    def prediction(self, task_id: UUID, job_id: UUID | None = None) -> PredictionJob | None:
        with closing(self._connect()) as connection, connection:
            self._expire_predictions(connection, task_id)
            if job_id is None:
                row = connection.execute(
                    "SELECT * FROM structure_predictions WHERE task_id = ? ORDER BY created_at DESC LIMIT 1",
                    (str(task_id),),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT * FROM structure_predictions WHERE task_id = ? AND id = ?",
                    (str(task_id), str(job_id)),
                ).fetchone()
        return PredictionJob.model_validate(dict(row)) if row else None

    def start_prediction(self, job_id: UUID) -> bool:
        with closing(self._connect()) as connection, connection:
            cursor = connection.execute(
                "UPDATE structure_predictions SET status = 'running' WHERE id = ? AND status = 'queued'",
                (str(job_id),),
            )
            return cursor.rowcount == 1

    def fail_prediction(self, job_id: UUID, error: str) -> None:
        with closing(self._connect()) as connection, connection:
            connection.execute(
                "UPDATE structure_predictions SET status = 'failed', error = ? WHERE id = ? AND status = 'running'",
                (error, str(job_id)),
            )
