from collections.abc import Callable
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Response

from app.domain.report import ReportSnapshot
from app.domain.tasks import AnalysisTask
from app.services.report import build_report, fasta_file
from app.services.report_pdf import render_report_pdf
from app.storage.tasks import TaskStore


def create_report_router(store: TaskStore, get_task: Callable[[UUID], AnalysisTask]) -> APIRouter:
    router = APIRouter(prefix="/api/v1/tasks/{task_id}/report", tags=["analysis report"])

    @router.get("")
    def report(task_id: UUID) -> ReportSnapshot:
        return build_report(get_task(task_id), store)

    @router.get("/{format}")
    def export(task_id: UUID, format: Literal["pdf", "json", "fasta"]) -> Response:
        task = get_task(task_id)
        if format == "fasta":
            data, media = fasta_file(task), "text/plain"
        else:
            result = build_report(task, store)
            if format == "pdf":
                data, media = render_report_pdf(result), "application/pdf"
            else:
                data, media = result.model_dump_json(indent=2).encode("utf-8"), "application/json"
        return Response(data, media_type=media, headers={
            "Content-Disposition": f'attachment; filename="protinsight-{task.id}.{format}"',
            "Cache-Control": "no-store",
        })

    return router
