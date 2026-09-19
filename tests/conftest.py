"""Shared pytest fixtures: isolated runtimes, sessions, API clients."""

import logging

import pytest
import pytest_asyncio

logging.disable(logging.CRITICAL)


@pytest_asyncio.fixture
async def runtime():
    from multimodal_os import MultimodalOS

    os = MultimodalOS()
    await os.initialize()
    yield os
    await os.shutdown()


@pytest_asyncio.fixture
async def session(runtime):
    return await runtime.start_session(user_id="test_user", vertical="field_technician")


@pytest_asyncio.fixture
async def sqlite_runtime(tmp_path):
    from multimodal_os import MultimodalOS

    os = MultimodalOS({"storage": "sqlite", "db_path": str(tmp_path / "test.db")})
    await os.initialize()
    yield os
    await os.shutdown()


@pytest.fixture
def api_client():
    from fastapi.testclient import TestClient

    from multimodal_os import MultimodalOS
    from src.api.app import create_app

    os = MultimodalOS()
    app = create_app(os)
    with TestClient(app) as client:
        yield client
