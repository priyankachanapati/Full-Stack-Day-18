from fastapi import APIRouter

from ticket_api import schemas

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> schemas.Health:
    return schemas.Health(status="ok")
