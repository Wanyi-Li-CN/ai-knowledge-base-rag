from fastapi import APIRouter
from app.services.metrics import get_metrics

router = APIRouter()

@router.get("")
async def metrics():
    return get_metrics()
