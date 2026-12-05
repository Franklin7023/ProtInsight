from collections.abc import Callable
from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.domain.annotation import AnnotationRequest
from app.domain.localization import LocalizationAnnotation, LocalizationWorkspace
from app.domain.tasks import AnalysisTask
from app.services.annotation import AnnotationError, AnnotationProvider
from app.services.localization import REFERENCE_ACCESSIONS, lookup_localization, prediction_for_task
from app.storage.tasks import TaskStore


def create_localization_router(
    store: TaskStore, get_task: Callable[[UUID], AnalysisTask], provider: AnnotationProvider,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/tasks/{task_id}/localization", tags=["subcellular localization"])

    @router.get("")
    def workspace(task_id: UUID) -> LocalizationWorkspace:
        task = get_task(task_id)
        annotation = store.get_localization_annotation(task_id)
        functional_annotation = store.get_functional_annotation(task_id) if annotation is None else None
        return LocalizationWorkspace(
            reference_accession=REFERENCE_ACCESSIONS.get(task.sequence_hash),
            suggested_accession=functional_annotation.accession if functional_annotation else None,
            prediction=prediction_for_task(task), annotation=annotation,
        )

    @router.post("/annotation")
    def annotate(task_id: UUID, request: AnnotationRequest) -> LocalizationAnnotation:
        task = get_task(task_id)
        try:
            annotation = lookup_localization(task, request.accession, provider)
        except AnnotationError as exc:
            raise HTTPException(exc.status, [{"type": exc.code, "msg": str(exc)}]) from exc
        store.save_localization_annotation(annotation)
        return annotation

    return router
