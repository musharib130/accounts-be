import pytest


@pytest.mark.asyncio
async def test_404_not_found(async_client):
    response = await async_client.get("/v1/nonexistent")
    assert response.status_code == 404
    data = response.json()
    assert "Not Found" in str(data)


@pytest.mark.asyncio
async def test_422_validation_error(async_client):
    response = await async_client.post(
        "/v1/echo",
        content="not-json",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    data = response.json()
    assert data["code"] == "validation_error"
    assert data["status"] == 422


@pytest.mark.asyncio
async def test_500_internal_error(async_client):
    response = await async_client.get("/v1/trigger-error")
    assert response.status_code == 500
    data = response.json()
    assert data["code"] == "internal_error"
    assert data["status"] == 500
