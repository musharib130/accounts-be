from pydantic import BaseModel

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health_check():
    return {"status": "ok"}


class TestInput(BaseModel):
    name: str
    value: int


@router.post("/echo")
def echo(input_data: TestInput):
    return input_data.model_dump()


@router.get("/trigger-error")
def trigger_error():
    raise ValueError("Simulated unhandled error")
