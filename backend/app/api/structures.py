import logging
from collections.abc import Callable
from typing import Annotated, Literal
from uuid import UUID
from zlib import decompress

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Response, UploadFile, status

from app.domain.annotation import AnnotationRequest
from app.domain.structure import PredictionJob, StructureArtifact, StructureWorkspace
from app.domain.tasks import AnalysisTask
from app.services.structure import (
    MAX_COORDINATE_BYTES,
    StructureError,
    StructureProvider,
    import_coordinates,
    reference_prediction_available,
)
from app.storage.tasks import TaskStore

logger = logging.getLogger(__name__)


def _http_error(error: StructureError) -> HTTPException:
    return HTTPException(error.status, [{"type": error.code, "msg": str(error)}])


def create_structure_router(
    store: TaskStore,
    get_task: Callable[[UUID], AnalysisTask],
    provider: StructureProvider,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/tasks/{task_id}/structures", tags=["structures"])

    @router.get("")
    def workspace(task_id: UUID) -> StructureWorkspace:
        task = get_task(task_id)
        annotation = store.get_functional_annotation(task_id)
        return StructureWorkspace(
            artifacts=store.list_structures(task_id),
            prediction=store.prediction(task_id),
            reference_prediction_available=reference_prediction_available(task),
            verified_accession=annotation.accession if annotation else None,
        )

    @router.post("/alphafold", status_code=status.HTTP_201_CREATED)
    def lookup(task_id: UUID, request: AnnotationRequest) -> StructureArtifact:
        task = get_task(task_id)
        try:
            result = provider.alphafold(task, request.accession)
        except StructureError as exc:
            raise _http_error(exc) from exc
        store.save_structure(result)
        return result.artifact

    @router.post("/upload", status_code=status.HTTP_201_CREATED)
    def upload(task_id: UUID, file: Annotated[UploadFile, File()]) -> StructureArtifact:
        task = get_task(task_id)
        try:
            result = import_coordinates(task, file.filename or "", file.file.read(MAX_COORDINATE_BYTES + 1))
        except StructureError as exc:
            raise _http_error(exc) from exc
        store.save_structure(result)
        return result.artifact

    def run_reference(task: AnalysisTask, job_id: UUID) -> None:
        if not store.start_prediction(job_id):
            return
        try:
            store.save_structure(provider.predict_reference(task), job_id=job_id)
        except StructureError as exc:
            store.fail_prediction(job_id, exc.code)
        except Exception:
            logger.exception("Reference structure prediction failed unexpectedly")
            store.fail_prediction(job_id, "prediction_interrupted")

    @router.post("/esmfold", status_code=status.HTTP_202_ACCEPTED)
    def submit_reference(task_id: UUID, background: BackgroundTasks) -> PredictionJob:
        task = get_task(task_id)
        if not reference_prediction_available(task):
            raise _http_error(StructureError(
                422, "structure_reference_only", "Live prediction is limited to the P69905 public reference."
            ))
        job, created = store.prepare_prediction(task_id)
        if created:
            background.add_task(run_reference, task, job.id)
        return job

    @router.get("/predictions/{job_id}")
    def prediction_status(task_id: UUID, job_id: UUID) -> PredictionJob:
        get_task(task_id)
        job = store.prediction(task_id, job_id)
        if job is None:
            raise HTTPException(404, "Structure prediction not found.")
        return job

    @router.get("/{artifact_id}/files/{format}")
    def coordinates(task_id: UUID, artifact_id: UUID, format: Literal["pdb", "cif"]) -> Response:
        data = store.structure_file(task_id, artifact_id, format)
        if data is None:
            raise HTTPException(404, "Structure file not found.")
        return Response(
            data, media_type="chemical/x-pdb" if format == "pdb" else "chemical/x-mmcif",
            headers={"Content-Disposition": f'attachment; filename="protinsight-{artifact_id}.{format}"'},
        )

    @router.get("/{artifact_id}/pae")
    def pae(task_id: UUID, artifact_id: UUID) -> Response:
        data = store.structure_file(task_id, artifact_id, "pae")
        if data is None:
            raise HTTPException(404, "Predicted aligned error data not found.")
        return Response(decompress(data), media_type="application/json")

    return router
