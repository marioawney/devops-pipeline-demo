"""Tests that run without a database: the db module is replaced with fakes."""
import json
import logging

import pytest
from fastapi.testclient import TestClient

import db
import main
from logging_setup import JsonFormatter


@pytest.fixture
def client(monkeypatch):
    async def ok_init_schema():
        return None

    async def ok_ping():
        return None

    monkeypatch.setattr(db, "init_schema", ok_init_schema)
    monkeypatch.setattr(db, "ping", ok_ping)
    with TestClient(main.app) as test_client:
        yield test_client


def test_healthz_does_not_touch_the_database(client, monkeypatch):
    async def exploding_ping():
        raise RuntimeError("database is down")

    monkeypatch.setattr(db, "ping", exploding_ping)
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readyz_ok(client):
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok"}


def test_readyz_reports_503_when_database_is_down(client, monkeypatch):
    async def exploding_ping():
        raise RuntimeError("connection refused")

    monkeypatch.setattr(db, "ping", exploding_ping)
    response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json()["database"] == "unavailable"


def test_create_item(client, monkeypatch):
    created = {"id": 1, "name": "first", "created_at": "2026-12-17T10:00:00Z"}

    async def fake_create_item(name):
        return {**created, "name": name}

    monkeypatch.setattr(db, "create_item", fake_create_item)
    response = client.post("/api/items", json={"name": "first"})
    assert response.status_code == 201
    assert response.json() == created


def test_create_item_rejects_empty_name(client):
    response = client.post("/api/items", json={"name": ""})
    assert response.status_code == 422


def test_list_items(client, monkeypatch):
    async def fake_list_items(limit):
        return [{"id": 2, "name": "b", "created_at": "2026-12-17T10:00:00Z"}][:limit]

    monkeypatch.setattr(db, "list_items", fake_list_items)
    response = client.get("/api/items?limit=5")
    assert response.status_code == 200
    assert response.json()["count"] == 1


def test_get_item_404(client, monkeypatch):
    async def fake_get_item(item_id):
        return None

    monkeypatch.setattr(db, "get_item", fake_get_item)
    response = client.get("/api/items/99")
    assert response.status_code == 404


def test_items_returns_503_when_database_is_down(client, monkeypatch):
    async def exploding_list_items(limit):
        raise RuntimeError("connection refused")

    monkeypatch.setattr(db, "list_items", exploding_list_items)
    response = client.get("/api/items")
    assert response.status_code == 503


def test_request_id_is_echoed_and_generated(client):
    first = client.get("/healthz")
    assert first.headers["x-request-id"]
    second = client.get("/healthz", headers={"x-request-id": "abc-123"})
    assert second.headers["x-request-id"] == "abc-123"


def test_requests_are_logged_with_structured_fields(client, caplog):
    with caplog.at_level(logging.INFO, logger="api"):
        client.get("/healthz")
    completed = [r for r in caplog.records if r.getMessage() == "request completed"]
    assert completed, "expected a request log line"
    record = completed[-1]
    assert record.path == "/healthz"
    assert record.status == 200
    assert isinstance(record.duration_ms, float)
    assert record.request_id


def test_json_formatter_emits_one_json_object():
    formatter = JsonFormatter("test-service")
    record = logging.LogRecord("api", logging.INFO, __file__, 1, "hello %s", ("world",), None)
    record.request_id = "req-1"
    parsed = json.loads(formatter.format(record))
    assert parsed["msg"] == "hello world"
    assert parsed["level"] == "INFO"
    assert parsed["service"] == "test-service"
    assert parsed["request_id"] == "req-1"
    assert parsed["ts"].endswith("Z")


def test_dsn_requires_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError):
        db.dsn()
