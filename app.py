"""Словник DevOps-термінів — навчальний веб-застосунок для практичних робіт.

Маршрути:
    GET    /                   веб-інтерфейс
    GET    /health             перевірка стану (для Docker/K8s/CI smoke-тесту)
    GET    /metrics            метрики Prometheus
    GET    /api/words          усі слова (?q=фільтр)
    GET    /api/words/<word>   визначення одного слова
    POST   /api/words          додати/оновити {"word": ..., "definition": ...}
    DELETE /api/words/<word>   видалити слово

Змінні оточення:
    APP_TITLE    заголовок сторінки (за замовчуванням "Словник DevOps")
    APP_VERSION  версія, що показується в інтерфейсі (для перевірки деплою)
    REDIS_HOST / REDIS_PORT / REDIS_PASSWORD — див. storage.py
"""
import json
import logging
import os
import sys
import time

from flask import Flask, Response, g, jsonify, render_template, request
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

from storage import normalize, storage_from_env, validate


class JsonFormatter(logging.Formatter):
    """Структуровані логи: один JSON-рядок на подію, з рівнем INFO/ERROR."""

    def format(self, record):
        entry = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        entry.update(getattr(record, "extra_fields", {}))
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


def setup_logging() -> logging.Logger:
    logger = logging.getLogger("dictionary")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.setLevel(os.getenv("LOG_LEVEL", "INFO"))
        logger.propagate = False
    return logger


def create_app(storage=None) -> Flask:
    app = Flask(__name__)
    app.json.ensure_ascii = False
    log = setup_logging()
    store = storage if storage is not None else storage_from_env()

    title = os.getenv("APP_TITLE", "Словник DevOps")
    version = os.getenv("APP_VERSION", "1.0.0")

    # Окремий реєстр метрик на кожен екземпляр застосунку (зручно для тестів)
    registry = CollectorRegistry()
    requests_total = Counter(
        "dictionary_http_requests_total",
        "Кількість HTTP-запитів",
        ["method", "endpoint", "status"],
        registry=registry,
    )
    latency = Histogram(
        "dictionary_request_duration_seconds",
        "Тривалість обробки запиту",
        ["endpoint"],
        registry=registry,
    )
    words_gauge = Gauge(
        "dictionary_words", "Кількість слів у словнику", registry=registry
    )
    lookups_total = Counter(
        "dictionary_lookups_total",
        "Пошуки слова за результатом",
        ["result"],
        registry=registry,
    )

    @app.before_request
    def _start_timer():
        g.started = time.perf_counter()

    @app.after_request
    def _record(response):
        endpoint = request.url_rule.rule if request.url_rule else "unknown"
        if endpoint != "/metrics":
            elapsed = time.perf_counter() - g.get("started", time.perf_counter())
            requests_total.labels(request.method, endpoint, response.status_code).inc()
            latency.labels(endpoint).observe(elapsed)
            log.info(
                "request",
                extra={
                    "extra_fields": {
                        "method": request.method,
                        "path": request.path,
                        "status": response.status_code,
                        "ms": round(elapsed * 1000, 2),
                    }
                },
            )
        return response

    @app.errorhandler(Exception)
    def _unhandled(exc):
        code = getattr(exc, "code", None)
        if isinstance(code, int) and code < 500:
            return jsonify(error=getattr(exc, "description", str(exc))), code
        log.error("unhandled error: %s", exc, exc_info=True)
        return jsonify(error="Внутрішня помилка сервера"), 500

    @app.get("/")
    def index():
        return render_template(
            "index.html", title=title, version=version, storage=store.name
        )

    @app.get("/health")
    def health():
        try:
            store.ping()
            return jsonify(status="ok", storage=store.name, version=version)
        except Exception as exc:  # noqa: BLE001 — будь-яка помилка = сервіс нездоровий
            log.error("health check failed: %s", exc)
            return jsonify(status="error", storage=store.name, error=str(exc)), 503

    @app.get("/metrics")
    def metrics():
        try:
            words_gauge.set(store.count())
        except Exception:  # noqa: BLE001
            pass
        return Response(generate_latest(registry), mimetype=CONTENT_TYPE_LATEST)

    @app.get("/api/words")
    def list_words():
        q = normalize(request.args.get("q", ""))
        words = store.list_words()
        if q:
            words = {
                w: d for w, d in words.items() if q in w or q in d.lower()
            }
        return jsonify(count=len(words), words=words)

    @app.get("/api/words/<word>")
    def get_word(word):
        key = normalize(word)
        definition = store.get(key)
        if definition is None:
            lookups_total.labels("miss").inc()
            return jsonify(error=f"Слово '{key}' не знайдено"), 404
        lookups_total.labels("hit").inc()
        return jsonify(word=key, definition=definition)

    @app.post("/api/words")
    def add_word():
        data = request.get_json(silent=True) or {}
        word = normalize(data.get("word", ""))
        definition = (data.get("definition") or "").strip()
        error = validate(word, definition)
        if error:
            return jsonify(error=error), 400
        created = store.put(word, definition)
        log.info("word saved", extra={"extra_fields": {"word": word, "created": created}})
        return jsonify(word=word, definition=definition), 201 if created else 200

    @app.delete("/api/words/<word>")
    def delete_word(word):
        key = normalize(word)
        if not store.delete(key):
            return jsonify(error=f"Слово '{key}' не знайдено"), 404
        log.info("word deleted", extra={"extra_fields": {"word": key}})
        return "", 204

    log.info("app started", extra={"extra_fields": {"storage": store.name, "version": version}})
    return app


# Точка входу для gunicorn: gunicorn app:app
app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
