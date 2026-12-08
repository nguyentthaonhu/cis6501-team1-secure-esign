"""Coordinator browser pages (Jinja2): the dashboard and the workflow status page.

These routes only render page shells. All data loading and actions go through the
existing JSON API (`/api/workflows*`) using vanilla JavaScript `fetch()` in `app/static/js/`.
"""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.services import workflow_service
from app.services.workflow_service import WorkflowNotFoundError
from app.templating import templates

router = APIRouter(include_in_schema=False)


@router.get("/", response_class=HTMLResponse)
def dashboard_page(request: Request) -> HTMLResponse:
    """Coordinator dashboard: list workflows, create a draft, activate drafts."""
    return templates.TemplateResponse(request, "dashboard.html", {"active_nav": "dashboard"})


@router.get("/workflows/{workflow_id}", response_class=HTMLResponse)
def workflow_status_page(
    workflow_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    """Coordinator status page: stage-by-stage progress, PDF preview, and final download."""
    try:
        workflow = workflow_service.get_workflow(db, workflow_id)
    except WorkflowNotFoundError:
        return templates.TemplateResponse(
            request,
            "message.html",
            {
                "active_nav": "dashboard",
                "tone": "error",
                "title": "Workflow not found",
                "text": f"There is no workflow with ID {workflow_id}. It may have been removed by a reset.",
                "show_dashboard_link": True,
            },
            status_code=404,
        )

    return templates.TemplateResponse(
        request,
        "workflow_status.html",
        {"active_nav": "dashboard", "workflow": workflow},
    )
