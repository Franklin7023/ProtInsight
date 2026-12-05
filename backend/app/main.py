import os
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, File, Form, HTTPException, Response, UploadFile, status
from pydantic import ValidationError

from app.api.localization import create_localization_router
from app.api.reports import create_report_router
from app.api.secondary import create_secondary_router
from app.api.structures import create_structure_router
from app.api.web import install_frontend
from app.domain.annotation import AnnotationRequest, FunctionalAnnotation
from app.domain.sequence import SequenceAnalysis
from app.domain.tasks import AnalysisTask, AnalysisTaskCreate
from app.services.annotation import AnnotationError, AnnotationProvider
from app.services.sequence import MAX_FASTA_BYTES, FastaFormatError, analyze_sequence, parse_fasta
from app.services.structure import StructureProvider
from app.storage.tasks import TaskStore

DEFAULT_DATABASE_PATH = Path(__file__).resolve().parents[1] / "data" / "protinsight.sqlite3"


def create_app(
    database_path: Path | None = None,
    annotation_provider: AnnotationProvider | None = None,
    structure_provider: StructureProvider | None = None,
    *,
    web_root: Path | None = None,
) -> FastAPI:
    path = database_path or Path(os.environ.get("PROTINSIGHT_DB_PATH", DEFAULT_DATABASE_PATH))
    store = TaskStore(path)
    annotation_provider = annotation_provider or AnnotationProvider()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        store.initialize()
        yield

    app = FastAPI(title="ProtInsight API", version="0.1.0", lifespan=lifespan)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        try:
            store.check()
        except sqlite3.Error as exc:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE, "Task storage is unavailable."
            ) from exc
        return {"status": "ok"}

    def persist_task(data: AnalysisTaskCreate, response: Response) -> AnalysisTask:
        task = AnalysisTask.create(data)
        store.save(task)
        response.headers["Location"] = f"/api/v1/tasks/{task.id}"
        return task

    @app.post("/api/v1/tasks", status_code=status.HTTP_201_CREATED)
    def create_task(data: AnalysisTaskCreate, response: Response) -> AnalysisTask:
        return persist_task(data, response)

    @app.post("/api/v1/tasks/fasta", status_code=status.HTTP_201_CREATED)
    def import_fasta(
        response: Response,
        file: Annotated[UploadFile, File()],
        name: Annotated[str | None, Form()] = None,
    ) -> AnalysisTask:
        content = file.file.read(MAX_FASTA_BYTES + 1)
        if len(content) > MAX_FASTA_BYTES:
            raise HTTPException(
                status.HTTP_413_CONTENT_TOO_LARGE,
                [{"type": "fasta_too_large", "msg": "FASTA must be at most 1 MiB."}],
            )
        try:
            data = parse_fasta(content, name)
        except FastaFormatError as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, [{"type": exc.code, "msg": str(exc)}]
            ) from exc
        except ValidationError as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                exc.errors(include_url=False, include_input=False),
            ) from exc
        return persist_task(data, response)

    @app.get("/api/v1/tasks/{task_id}")
    def get_task(task_id: UUID) -> AnalysisTask:
        task = store.get(task_id)
        if task is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Analysis task not found.")
        return task

    @app.get("/api/v1/tasks/{task_id}/sequence-analysis")
    def get_sequence_analysis(task_id: UUID) -> SequenceAnalysis | None:
        get_task(task_id)
        return store.get_sequence_analysis(task_id)

    @app.post("/api/v1/tasks/{task_id}/sequence-analysis")
    def run_sequence_analysis(task_id: UUID) -> SequenceAnalysis:
        task = get_task(task_id)
        saved = store.get_sequence_analysis(task_id)
        if saved is not None:
            return saved
        return store.save_sequence_analysis(analyze_sequence(task))

    @app.get("/api/v1/tasks/{task_id}/functional-annotation")
    def get_annotation(task_id: UUID) -> FunctionalAnnotation | None:
        get_task(task_id)
        return store.get_functional_annotation(task_id)

    @app.post("/api/v1/tasks/{task_id}/functional-annotation")
    def annotate_task(task_id: UUID, request: AnnotationRequest) -> FunctionalAnnotation:
        task = get_task(task_id)
        try:
            annotation = annotation_provider.lookup(task, request.accession)
        except AnnotationError as exc:
            raise HTTPException(exc.status, [{"type": exc.code, "msg": str(exc)}]) from exc
        store.save_functional_annotation(annotation)
        return annotation

    app.include_router(create_structure_router(store, get_task, structure_provider or StructureProvider()))
    app.include_router(create_secondary_router(store, get_task))
    app.include_router(create_localization_router(store, get_task, annotation_provider))
    app.include_router(create_report_router(store, get_task))
    configured_web_root = os.environ.get("PROTINSIGHT_WEB_ROOT")
    if web_root is None and configured_web_root:
        web_root = Path(configured_web_root)
    if web_root is not None:
        install_frontend(app, web_root)
    return app


app = create_app()
