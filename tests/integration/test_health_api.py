import pytest


@pytest.mark.asyncio
async def test_health_endpoint_exists(async_client):
    response = await async_client.get("/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data == {"status": "ok"}


@pytest.mark.asyncio
async def test_health_endpoint_no_auth(async_client):
    response = await async_client.get("/v1/health", headers={})
    assert response.status_code == 200
