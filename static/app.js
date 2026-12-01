// Клієнтська частина словника: працює лише через REST API застосунку.
const list = document.getElementById("list");
const search = document.getElementById("search");
const count = document.getElementById("count");
const form = document.getElementById("add-form");
const msg = document.getElementById("msg");

function showMessage(text, isError = false) {
  msg.textContent = text;
  msg.className = isError ? "msg error" : "msg";
}

function render(words) {
  list.replaceChildren();
  for (const [word, definition] of Object.entries(words)) {
    const li = document.createElement("li");
    const body = document.createElement("div");
    const title = document.createElement("div");
    title.className = "word";
    title.textContent = word;
    const def = document.createElement("p");
    def.className = "def";
    def.textContent = definition;
    body.append(title, def);

    const del = document.createElement("button");
    del.className = "del";
    del.textContent = "Видалити";
    del.addEventListener("click", () => removeWord(word));

    li.append(body, del);
    list.append(li);
  }
}

async function load() {
  const q = encodeURIComponent(search.value.trim());
  const res = await fetch(`/api/words?q=${q}`);
  const data = await res.json();
  count.textContent = `Знайдено слів: ${data.count}`;
  render(data.words);
}

async function removeWord(word) {
  const res = await fetch(`/api/words/${encodeURIComponent(word)}`, { method: "DELETE" });
  showMessage(res.ok ? `Слово «${word}» видалено` : "Не вдалося видалити", !res.ok);
  load();
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const payload = {
    word: document.getElementById("word").value,
    definition: document.getElementById("definition").value,
  };
  const res = await fetch("/api/words", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) {
    showMessage(data.error || "Помилка збереження", true);
    return;
  }
  showMessage(res.status === 201 ? `Додано «${data.word}»` : `Оновлено «${data.word}»`);
  form.reset();
  load();
});

let timer;
search.addEventListener("input", () => {
  clearTimeout(timer);
  timer = setTimeout(load, 200);
});

load();
