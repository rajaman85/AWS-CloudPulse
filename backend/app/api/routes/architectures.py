"""Architecture Cost Twin API routes (strictly tenant-isolated)."""

from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.db.models import User
from app.schemas.architecture import (
    ArchCatalogResponse,
    ArchCompareConfigsRequest,
    ArchCompareConfigsResponse,
    ArchEstimateRequest,
    ArchProjectCreate,
    ArchProjectDetailOut,
    ArchProjectSummaryOut,
    ArchProjectUpdate,
    ArchitectureEstimateResponse,
    PlannedVsActualRequest,
    PlannedVsActualResponse,
)
from app.services.architecture_service import (
    compare_configurations,
    compare_planned_vs_actual,
    create_project,
    delete_project,
    estimate_architecture,
    get_architecture_catalog,
    get_project,
    list_projects,
    update_project,
)
from app.services.aws_client import ConnectionAccessDeniedError


router = APIRouter(prefix="/architectures", tags=["architecture-cost-twin"])


@router.get("/catalog", response_model=ArchCatalogResponse)
def read_architecture_catalog(_: User = Depends(get_current_user)):
    return get_architecture_catalog()


@router.post("/estimate", response_model=ArchitectureEstimateResponse)
def preview_architecture_estimate(
    body: ArchEstimateRequest,
    _: User = Depends(get_current_user),
):
    return estimate_architecture(body.components)


@router.post("/compare", response_model=ArchCompareConfigsResponse)
def compare_architecture_configs(
    body: ArchCompareConfigsRequest,
    _: User = Depends(get_current_user),
):
    return compare_configurations(body)


@router.get("", response_model=List[ArchProjectSummaryOut])
def list_architecture_projects(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list_projects(db, current_user)


@router.post("", response_model=ArchProjectDetailOut, status_code=201)
def create_architecture_project(
    body: ArchProjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return create_project(db, current_user, body)
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.get("/{project_id}", response_model=ArchProjectDetailOut)
def get_architecture_project(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return get_project(db, current_user, project_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.put("/{project_id}", response_model=ArchProjectDetailOut)
def update_architecture_project(
    project_id: int,
    body: ArchProjectUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return update_project(db, current_user, project_id, body)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.delete("/{project_id}")
def delete_architecture_project(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        delete_project(db, current_user, project_id)
        return {"deleted": True, "project_id": project_id}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.post("/{project_id}/planned-vs-actual", response_model=PlannedVsActualResponse)
def run_planned_vs_actual(
    project_id: int,
    body: PlannedVsActualRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return compare_planned_vs_actual(db, current_user, project_id, body)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
