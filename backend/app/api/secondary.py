from collections.abc import Callable
from typing import NoReturn
from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.domain.secondary import SecondaryArtifactOption, SecondaryResult, SecondaryWorkspace
from app.domain.structure import StructureArtifact
from app.domain.tasks import AnalysisTask
from app.services.secondary import (
    SecondaryError, coordinate_assignment, dssp_command, reference_available, reference_prediction,
)
from app.storage.tasks import TaskStore


def _raise_http(error: SecondaryError) -> NoReturn:
    raise HTTPException(error.status, [{"type": error.code, "msg": str(error)}]) from error


def create_secondary_router(store: TaskStore, get_task: Callable[[UUID], AnalysisTask]) -> APIRouter:
    router = APIRouter(prefix="/api/v1/tasks/{task_id}/secondary-structure", tags=["secondary structure"])

    def get_artifact(task_id: UUID, artifact_id: UUID) -> StructureArtifact:
        get_task(task_id)
        artifact = store.get_structure(task_id, artifact_id)
        if artifact is None:
            raise HTTPException(404, "Structure artifact not found in this task.")
        return artifact

    @router.get("")
    def workspace(task_id: UUID) -> SecondaryWorkspace:
        task = get_task(task_id)
        command = dssp_command()
        return SecondaryWorkspace(
            reference_available=reference_available(task), dssp_version=command.version if command else None,
            artifacts=[SecondaryArtifactOption(id=item.id, label=item.label, source=item.source)
                       for item in store.list_structures(task_id)],
        )

    @router.get("/s4pred")
    def saved_prediction(task_id: UUID) -> SecondaryResult | None:
        get_task(task_id)
        return store.get_secondary(task_id, "s4pred")

    @router.post("/s4pred")
    def load_prediction(task_id: UUID) -> SecondaryResult:
        task = get_task(task_id)
        saved = store.get_secondary(task_id, "s4pred")
        if saved is not None:
            return saved
        try:
            result = reference_prediction(task)
        except SecondaryError as exc:
            _raise_http(exc)
        return store.save_secondary("s4pred", result)

    @router.get("/dssp/{artifact_id}")
    def saved_assignment(task_id: UUID, artifact_id: UUID) -> SecondaryResult | None:
        get_artifact(task_id, artifact_id)
        return store.get_secondary(task_id, f"dssp:{artifact_id}")

    @router.post("/dssp/{artifact_id}")
    def run_assignment(task_id: UUID, artifact_id: UUID) -> SecondaryResult:
        artifact = get_artifact(task_id, artifact_id)
        key = f"dssp:{artifact.id}"
        saved = store.get_secondary(task_id, key)
        if saved is not None:
            return saved
        command = dssp_command()
        if command is None:
            raise HTTPException(503, [{"type": "dssp_unavailable", "msg": "DSSP 4 is unavailable."}])
        kind = "cif" if "cif" in artifact.formats else "pdb"
        data = store.structure_file(task_id, artifact.id, kind)
        if data is None:
            raise HTTPException(404, "Structure coordinate file not found.")
        try:
            result = coordinate_assignment(artifact, data, kind, command)
        except SecondaryError as exc:
            _raise_http(exc)
        return store.save_secondary(key, result)

    return router
