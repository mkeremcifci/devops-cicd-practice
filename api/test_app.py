from fastapi.testclient import TestClient
import pytest

import app as api_module


class FakeRedis:
    def __init__(self) -> None:
        self.counters: dict[str, int] = {}
        self.should_fail_ping = False

    def ping(self) -> bool:
        if self.should_fail_ping:
            raise ConnectionError("Redis unavailable")
        return True

    def incr(self, key: str) -> int:
        self.counters[key] = self.counters.get(key, 0) + 1
        return self.counters[key]


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    fake_redis = FakeRedis()
    monkeypatch.setattr(api_module, "r", fake_redis)
    return TestClient(api_module.app)


def test_health_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_info_returns_expected_fields(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("REDIS_HOST", "redis-test")
    response = client.get("/info")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "api"
    assert body["redis_host"] == "redis-test"
    assert isinstance(body["hostname"], str) and len(body["hostname"]) > 0


def test_visits_increments_counter(client: TestClient) -> None:
    first = client.get("/visits")
    second = client.get("/visits")
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == {"visits": 1}
    assert second.json() == {"visits": 2}


def test_health_fails_when_redis_down(client: TestClient) -> None:
    api_module.r.should_fail_ping = True
    with pytest.raises(ConnectionError):
        client.get("/health")

