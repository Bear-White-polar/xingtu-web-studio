from __future__ import annotations

import sys
from pathlib import Path

import cv2
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
FIXTURES = ROOT / "tests" / "fixtures"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def portrait_bytes() -> bytes:
    return (FIXTURES / "astronaut.png").read_bytes()


@pytest.fixture(scope="session")
def portrait_bgr() -> cv2.typing.MatLike:
    return cv2.imread(str(FIXTURES / "astronaut.png"))


@pytest.fixture(scope="session")
def triptych_bytes() -> bytes:
    return (FIXTURES / "group-triptych.png").read_bytes()


@pytest.fixture(scope="session")
def triptych_bgr() -> cv2.typing.MatLike:
    return cv2.imread(str(FIXTURES / "group-triptych.png"))
