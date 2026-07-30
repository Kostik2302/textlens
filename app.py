import json
import math
import os
import re
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

TOKEN = re.compile(r"[a-zа-яё0-9]{2,}", re.IGNORECASE)
STOP_WORDS = {
    "для", "как", "или", "это", "при", "что", "его", "она", "они", "так",
    "the", "and", "with", "from", "that", "this", "into",
}


def tokenize(text):
    return [word.lower() for word in TOKEN.findall(text) if word.lower() not in STOP_WORDS]


class SearchIndex:
    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.lock = threading.RLock()
        self.documents = []
        if self.path and self.path.exists():
            self.documents = json.loads(self.path.read_text(encoding="utf-8"))
        if not self.documents:
            self.documents = list(DEMO_DOCUMENTS)

    def add(self, title, text, tags):
        with self.lock:
            next_id = max((item["id"] for item in self.documents), default=0) + 1
            document = {"id": next_id, "title": title.strip(), "text": text.strip(), "tags": tags}
            self.documents.append(document)
            self._save()
            return document

    def search(self, query, limit=10):
        terms = tokenize(query)
        if not terms:
            return []
        with self.lock:
            documents = list(self.documents)
        tokenized = [tokenize(f'{item["title"]} {item["text"]} {" ".join(item["tags"])}') for item in documents]
        frequencies = Counter(term for words in tokenized for term in set(words))
        results = []
        for document, words in zip(documents, tokenized):
            counts = Counter(words)
            norm = max(len(words), 1)
            contributions = {}
            for term in terms:
                tf = counts[term] / norm
                idf = math.log((len(documents) + 1) / (frequencies[term] + 1)) + 1
                contributions[term] = round(tf * idf, 6)
            score = sum(contributions.values())
            if score:
                matched = sorted(contributions, key=contributions.get, reverse=True)
                result = dict(document)
                result["score"] = round(score, 6)
                result["matched_terms"] = matched
                result["excerpt"] = make_excerpt(document["text"], matched)
                results.append(result)
        results.sort(key=lambda item: (-item["score"], item["title"]))
        return results[:limit]

    def all(self):
        with self.lock:
            return list(self.documents)

    def _save(self):
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.documents, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.path)


def make_excerpt(text, terms):
    lowered = text.lower()
    positions = [lowered.find(term) for term in terms if lowered.find(term) >= 0]
    start = max(min(positions, default=0) - 70, 0)
    end = min(start + 240, len(text))
    prefix = "…" if start else ""
    suffix = "…" if end < len(text) else ""
    return prefix + text[start:end].strip() + suffix


class Handler(BaseHTTPRequestHandler):
    index = None

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.send_content(200, PAGE.encode(), "text/html; charset=utf-8")
        elif parsed.path == "/api/search":
            query = parse_qs(parsed.query).get("q", [""])[0]
            self.send_json(200, {"query": query, "results": self.index.search(query)})
        elif parsed.path == "/api/documents":
            self.send_json(200, self.index.all())
        elif parsed.path == "/health":
            self.send_json(200, {"status": "ok"})
        else:
            self.send_json(404, {"error": "Не найдено"})

    def do_POST(self):
        if self.path != "/api/documents":
            self.send_json(404, {"error": "Не найдено"})
            return
        try:
            size = min(int(self.headers.get("Content-Length", "0")), 200_000)
            payload = json.loads(self.rfile.read(size))
            title = str(payload.get("title", "")).strip()
            text = str(payload.get("text", "")).strip()
            tags = [str(tag).strip() for tag in payload.get("tags", []) if str(tag).strip()]
            if len(title) < 3 or len(text) < 20:
                raise ValueError
            self.send_json(201, self.index.add(title, text, tags))
        except (ValueError, TypeError, json.JSONDecodeError):
            self.send_json(400, {"error": "Укажите заголовок и текст длиной от 20 символов"})

    def send_json(self, status, value):
        self.send_content(status, json.dumps(value, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def send_content(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        return


DEMO_DOCUMENTS = [
    {"id": 1, "title": "Распределённая обработка событий", "tags": ["Kafka", "Go"], "text": "Потоковая архитектура отделяет приём событий от обработки. Брокер сообщений сглаживает всплески нагрузки, а идемпотентный consumer исключает повторные записи."},
    {"id": 2, "title": "Индексы PostgreSQL", "tags": ["PostgreSQL", "данные"], "text": "Составной индекс ускоряет запросы, которые используют ведущие столбцы. План выполнения помогает обнаружить последовательное сканирование и оценить стоимость операции."},
    {"id": 3, "title": "Метрики веб-сервиса", "tags": ["Prometheus", "SRE"], "text": "Для наблюдаемости веб-сервиса измеряют частоту запросов, процент ошибок и распределение задержки. Перцентили лучше среднего значения показывают пользовательский опыт."},
    {"id": 4, "title": "Объяснимый текстовый поиск", "tags": ["TF-IDF", "поиск"], "text": "TF-IDF повышает вес редких терминов и уменьшает влияние слов, которые встречаются во многих документах. Результат можно объяснить вкладом каждого слова запроса."},
]

PAGE = """<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>TextLens</title><style>
*{box-sizing:border-box}body{margin:0;background:#f1eadb;color:#29241c;font:16px Georgia,serif}.top{border-bottom:1px solid #bdb29f;padding:22px 6vw;display:flex;justify-content:space-between;letter-spacing:.08em}.hero{max-width:980px;margin:80px auto 50px;padding:0 22px;text-align:center}.eyebrow{text-transform:uppercase;font:12px Arial;letter-spacing:.25em;color:#8a3c28}h1{font-size:68px;font-weight:normal;margin:18px 0 14px}p{line-height:1.55}.search{display:flex;background:#fff;border:1px solid #bdb29f;margin:38px auto 15px;max-width:760px;padding:8px;box-shadow:8px 8px 0 #d8cdbb}.search input{flex:1;border:0;padding:15px;font:18px Georgia;outline:none}.search button,.add button{border:0;background:#8a3c28;color:white;padding:0 25px;font-weight:bold;cursor:pointer}.count{font:13px Arial;color:#766d60}.layout{max-width:1080px;margin:auto;padding:0 22px 70px;display:grid;grid-template-columns:1fr 300px;gap:35px}.item{border-top:1px solid #bdb29f;padding:25px 3px}.item h2{margin:0 0 7px;font-size:27px;font-weight:normal}.tag{display:inline-block;background:#dfd2bd;padding:4px 8px;margin:5px 4px 0 0;font:11px Arial}.score{float:right;color:#8a3c28;font:bold 13px Arial}.terms{font:12px Arial;color:#8a3c28}.add{background:#29241c;color:#eee4d2;padding:22px;height:max-content}.add h3{font-size:23px;font-weight:normal}.add input,.add textarea{width:100%;margin:5px 0 12px;padding:10px;background:#3b352c;color:white;border:1px solid #655d52}.add textarea{height:130px}.add button{width:100%;height:42px}@media(max-width:750px){h1{font-size:45px}.layout{grid-template-columns:1fr}.search button{padding:0 12px}}
</style></head><body><header class="top"><b>TEXTLENS</b><span>поиск с объяснением</span></header><section class="hero"><div class="eyebrow">Локальная коллекция знаний</div><h1>Найдите важное<br>в собственных текстах</h1><p>Поиск ранжирует материалы по TF-IDF и показывает,<br>какие слова повлияли на результат.</p><form class="search"><input id="query" placeholder="Например: обработка событий"><button>Искать</button></form><div class="count" id="count">Введите запрос</div></section><main class="layout"><section id="results"></section><form class="add" id="add"><h3>Добавить заметку</h3><input name="title" placeholder="Заголовок" required><textarea name="text" placeholder="Текст документа" required></textarea><input name="tags" placeholder="Теги через запятую"><button>Сохранить</button></form></main><script>
const results=document.querySelector("#results"),count=document.querySelector("#count"),query=document.querySelector("#query");document.querySelector(".search").onsubmit=async e=>{e.preventDefault();const data=await fetch("/api/search?q="+encodeURIComponent(query.value)).then(r=>r.json());count.textContent="Найдено документов: "+data.results.length;results.innerHTML=data.results.map(x=>`<article class="item"><span class="score">${x.score.toFixed(4)}</span><h2>${x.title}</h2><div class="terms">Совпало: ${x.matched_terms.join(", ")}</div><p>${x.excerpt}</p>${x.tags.map(t=>`<span class="tag">${t}</span>`).join("")}</article>`).join("")||"<p>Совпадений не найдено.</p>"};document.querySelector("#add").onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target),response=await fetch("/api/documents",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({title:f.get("title"),text:f.get("text"),tags:f.get("tags").split(",")})});if(response.ok){e.target.reset();query.value=f.get("title");document.querySelector(".search").requestSubmit()}else alert((await response.json()).error)};
</script></body></html>"""


def run():
    Handler.index = SearchIndex(os.getenv("DATA_PATH", "data/documents.json"))
    server = ThreadingHTTPServer(("0.0.0.0", int(os.getenv("PORT", "8080"))), Handler)
    server.serve_forever()


if __name__ == "__main__":
    run()
