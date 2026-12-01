"""Сховища для словника: у пам'яті (за замовчуванням) або в Redis.

Вибір робиться змінними оточення:
    REDIS_HOST      - якщо задано, використовується Redis (наприклад, "db")
    REDIS_PORT      - порт Redis (за замовчуванням 6379)
    REDIS_PASSWORD  - пароль Redis (необов'язково)
"""
from __future__ import annotations  # щоб "str | None" працювало і на Python 3.9 (системний python3 на macOS)

import os

# Початкові слова: невеликий словник DevOps-термінів
SEED_WORDS = {
    "container": "Ізольований процес із власною файловою системою, мережею та обмеженнями ресурсів, запущений з образу.",
    "image": "Незмінний шаблон (набір шарів) для створення контейнерів.",
    "pipeline": "Автоматизована послідовність кроків збірки, тестування та розгортання.",
    "idempotency": "Властивість операції давати той самий результат при повторному виконанні.",
    "deployment": "Об'єкт Kubernetes, що підтримує потрібну кількість реплік Pod.",
    "artifact": "Результат збірки, який зберігається і передається на наступні етапи.",
}

MAX_WORD = 64
MAX_DEFINITION = 500


def normalize(word: str) -> str:
    return (word or "").strip().lower()


def validate(word: str, definition: str) -> str | None:
    """Повертає текст помилки або None, якщо дані коректні."""
    if not word:
        return "Поле 'word' не може бути порожнім"
    if len(word) > MAX_WORD:
        return f"Слово довше за {MAX_WORD} символів"
    if not definition or not definition.strip():
        return "Поле 'definition' не може бути порожнім"
    if len(definition) > MAX_DEFINITION:
        return f"Визначення довше за {MAX_DEFINITION} символів"
    return None


class MemoryStorage:
    """Сховище у пам'яті процесу. Дані зникають після перезапуску."""

    name = "memory"

    def __init__(self, seed: dict | None = None):
        self._data = dict(SEED_WORDS if seed is None else seed)

    def ping(self) -> bool:
        return True

    def list_words(self) -> dict:
        return dict(sorted(self._data.items()))

    def get(self, word: str) -> str | None:
        return self._data.get(word)

    def put(self, word: str, definition: str) -> bool:
        """Зберігає слово. Повертає True, якщо слово нове."""
        created = word not in self._data
        self._data[word] = definition
        return created

    def delete(self, word: str) -> bool:
        return self._data.pop(word, None) is not None

    def count(self) -> int:
        return len(self._data)


class RedisStorage:
    """Сховище в Redis: усі слова лежать в одному хеші (HSET)."""

    name = "redis"

    def __init__(self, client, key: str = "dictionary", seed: dict | None = None):
        self.client = client
        self.key = key
        self._seed = SEED_WORDS if seed is None else seed
        self._seeded = False

    def _seed_once(self):
        # Redis може стартувати пізніше за застосунок (depends_on не чекає
        # готовності), тому початкові слова пишемо при першому зверненні.
        if not self._seeded:
            if self._seed and not self.client.exists(self.key):
                self.client.hset(self.key, mapping=self._seed)
            self._seeded = True

    def ping(self) -> bool:
        return bool(self.client.ping())

    def list_words(self) -> dict:
        self._seed_once()
        return dict(sorted(self.client.hgetall(self.key).items()))

    def get(self, word: str) -> str | None:
        self._seed_once()
        return self.client.hget(self.key, word)

    def put(self, word: str, definition: str) -> bool:
        self._seed_once()
        return bool(self.client.hset(self.key, word, definition))

    def delete(self, word: str) -> bool:
        self._seed_once()
        return bool(self.client.hdel(self.key, word))

    def count(self) -> int:
        self._seed_once()
        return int(self.client.hlen(self.key))


def storage_from_env():
    host = os.getenv("REDIS_HOST")
    if not host:
        return MemoryStorage()
    import redis  # імпорт тут, щоб без Redis застосунок працював і без пакета

    client = redis.Redis(
        host=host,
        port=int(os.getenv("REDIS_PORT", "6379")),
        password=os.getenv("REDIS_PASSWORD") or None,
        decode_responses=True,
        socket_connect_timeout=3,
    )
    return RedisStorage(client)
