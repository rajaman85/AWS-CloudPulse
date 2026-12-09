"""What-if cost simulator routes."""

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.db.models import User
from app.schemas.simulator import SimulationRequest, SimulationResponse, SimulatorCatalogResponse
from app.services.simulator_service import get_simulator_catalog, run_simulation


router = APIRouter(prefix="/simulator", tags=["simulator"])


@router.get("/catalog", response_model=SimulatorCatalogResponse)
def simulator_catalog(_: User = Depends(get_current_user)):
    return get_simulator_catalog()


@router.post("/calculate", response_model=SimulationResponse)
def calculate_simulation(
    body: SimulationRequest,
    _: User = Depends(get_current_user),
):
    return run_simulation(body)
