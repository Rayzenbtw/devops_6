import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from storage import MemoryStorage, RedisStorage  # noqa: E402


@pytest.fixture
def client():
    app = create_app(MemoryStorage())
    app.config["TESTING"] = True
    return app.test_client()


def test_health_returns_ok(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"


def test_index_page_renders(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "Словник DevOps" in res.get_data(as_text=True)


def test_list_contains_seed_words(client):
    data = client.get("/api/words").get_json()
    assert data["count"] >= 5
    assert "container" in data["words"]


def test_search_filters_words(client):
    data = client.get("/api/words?q=pipe").get_json()
    assert list(data["words"]) == ["pipeline"]


def test_lookup_is_case_insensitive(client):
    res = client.get("/api/words/  CONTAINER")
    assert res.status_code == 200
    assert res.get_json()["word"] == "container"


def test_unknown_word_returns_404(client):
    assert client.get("/api/words/nonexistent").status_code == 404


def test_add_update_and_delete_word(client):
    res = client.post("/api/words", json={"word": "Helm", "definition": "Пакетний менеджер для K8s"})
    assert res.status_code == 201
    res = client.post("/api/words", json={"word": "helm", "definition": "Менеджер чартів"})
    assert res.status_code == 200
    assert client.get("/api/words/helm").get_json()["definition"] == "Менеджер чартів"
    assert client.delete("/api/words/helm").status_code == 204
    assert client.delete("/api/words/helm").status_code == 404


@pytest.mark.parametrize(
    "payload",
    [{}, {"word": "", "definition": "x"}, {"word": "x", "definition": "  "}, {"word": "a" * 65, "definition": "x"}],
)
def test_invalid_payload_returns_400(client, payload):
    assert client.post("/api/words", json=payload).status_code == 400


def test_metrics_exposed(client):
    client.get("/api/words")
    body = client.get("/metrics").get_data(as_text=True)
    assert "dictionary_http_requests_total" in body
    assert "dictionary_words" in body


def test_redis_storage_with_fake_redis():
    fakeredis = pytest.importorskip("fakeredis")
    store = RedisStorage(fakeredis.FakeRedis(decode_responses=True))
    assert store.count() >= 5
    assert store.put("terraform", "IaC-інструмент") is True
    assert store.get("terraform") == "IaC-інструмент"
    assert store.delete("terraform") is True
