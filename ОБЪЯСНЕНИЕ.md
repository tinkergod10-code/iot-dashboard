# Как сделано задание: шпаргалка к защите (Task 8)

## Общая схема

```
Arduino UNO R4 WiFi --publish--> MQTT broker 192.168.232.253:1883
                                     |  subscribe arduino/...
                                     v
             [MQTT-поток paho]  handle_message() -> parse_payload() -> SensorStore (Lock)
                                                                          ^
             [Flask-потоки]  /api/sensors  ---- читает snapshot() --------+
                                     |
                         браузер: fetch() каждую 1 c -> обновляет карточки
```

Конвейер: **промпт → агент (RAG + LLM) → код → pytest → исправление ошибок → одобрение человеком → git push → Jenkins → Docker → работающее приложение.**

---

## Task 1. Исследование MQTT

`tools/mqtt_probe.py` подписывается на 5 топиков (с `--all` — на `arduino/#`, чтобы найти и другие топики), печатает каждое сообщение и в конце даёт сводку по каждому топику: формат (JSON или текст), ключи, типы данных, минимум и максимум.

**Обязательно запустите его в лаборатории** и впишите результат в таблицу ниже. Без этого Task 1 не закрыт: отсюда к брокеру в вашей локальной сети не подключиться.

| Топик | Пример payload | Ключи / типы | Единицы |
|---|---|---|---|
| arduino/thermo | ? | ? | °C, % |
| arduino/distance | ? | ? | cm |
| arduino/knob | ? | ? | 0–1023 / % |
| arduino/movement | ? | ? | bool |
| arduino/buttons | ? | ? | bool / 0-1 |

Если единицы окажутся другими, поправьте `TOPIC_INFO` в `app/config.py`. Парсер менять не нужно, он понимает любой из этих форматов.

---

## Task 2. RAG: как это работает

RAG (Retrieval-Augmented Generation) — это когда перед запросом к LLM мы **находим нужные куски документации** и вставляем их в промпт. Тогда модель пишет код по актуальным API (например, paho-mqtt 2.x), а не по памяти.

Что делает `agent/agent.py`:
1. **Загрузка:** берёт все `knowledge_base/*.md` (6 документов: MQTT, Flask, JSON, потоки, real-time визуализация, тестирование).
2. **Чанкинг:** режет каждый документ по заголовкам `## ` на куски до 1200 символов, получается 33 чанка.
3. **Индексация (TF-IDF):** каждый чанк превращается в вектор весов слов.
   - TF — как часто слово встречается в чанке;
   - IDF = log((1+N)/(1+df)) + 1 — редкие слова весят больше (слово «reconnect» информативнее, чем «python»);
   - вектор нормализуется по длине; индекс сохраняется в `rag_index.pkl`.
   - Стемминг: «reconnection» и «reconnecting» сводятся к «reconnect».
4. **Поиск:** запрос превращается в такой же вектор, считается **косинусное сходство** с каждым чанком, берутся top-k.
5. **Генерация:** найденные чанки идут в промпт в блоке `DOCUMENTATION CONTEXT`.

Как показать на защите:
```
python agent/agent.py build-kb
python agent/agent.py query "how to reconnect to mqtt broker automatically"
→ 0.420 | 01_mqtt_python.md | Automatic reconnection
```
Если на курсе использовали embeddings + ChromaDB/FAISS, принцип тот же. Отличается только способ построения векторов: нейросетевые embeddings вместо TF-IDF.

---

## Task 3. Настройка агента

Все настройки собраны в начале `agent.py`:
- `SOURCE_FILES` — белый список файлов, которые агенту разрешено создавать. Файл с другим путём из ответа LLM будет пропущен (защита от записи куда попало).
- `MQTT` — хост, порт, топики (подставляются в промпт).
- `PROMPTS` — готовые промпты разработки: `dashboard`, `tests`, `docker`.
- `DEPENDENCIES` — зависимости приложения.
- `TEST_COMMANDS` — `compileall` (проверка синтаксиса) и `pytest`.
- `GIT` — remote и ветка.
- `LLM_PROVIDER` — `ollama` (локально), `openai` или `anthropic`.

Цикл в `develop()`:
1. RAG-поиск → 2. LLM генерирует файлы в формате `### FILE: путь` + блок кода → 3. запуск тестов → 4. если тесты упали, вывод pytest отправляется обратно в LLM («исправь»), максимум 3 раза → 5. `publish()`: ещё раз тесты, `git status`, затем **вопрос человеку «yes»**, и только после этого `git add / commit / push`. Без «yes» ничего не публикуется.

---

## Task 4. Приложение: по файлам

**`payload.py`**: превращает байты из MQTT в словарь.
- Принимает JSON-объект `{"temperature":24.5}`, число `24.5`, `true/HIGH/1`, `temp:24.5,hum:40`.
- Вложенный JSON уплощается: `{"s":{"t":1}}` → `{"s.t":1}`.
- Отклоняет пустые, слишком большие (>4 КБ), не-UTF-8, битый JSON, NaN/Infinity и выбрасывает единое исключение `InvalidPayload`.

**`sensor_store.py`**: хранилище последних значений.
- Пишет MQTT-поток, читают Flask-потоки **одновременно**, поэтому все операции идут под `threading.Lock`.
- `get()` и `snapshot()` отдают **копии** (`deepcopy`), чтобы никто не читал словарь, пока его меняют.
- Время берётся через параметр `clock`, поэтому в тестах его можно подменить.

**`mqtt_client.py`**: класс MQTTWorker.
- `connect_async()` + `loop_start()`: подключение в фоновом потоке, а если брокер недоступен, исключения нет.
- `reconnect_delay_set(1, 30)`: paho сам переподключается с задержкой от 1 до 30 секунд. Это и есть **восстановление после обрыва**.
- Подписка делается **в `on_connect`**: после переподключения подписки теряются, а `on_connect` вызывается снова.
- `on_disconnect` ставит статус «reconnecting», он виден на дашборде.
- `handle_message()` содержит всю логику и никогда не падает: неизвестный топик или битые данные только увеличивают счётчик ошибок.

**`web.py`**: Flask app factory `create_app(store, status_provider)`. Зависимости передаются снаружи, поэтому в тестах можно подставить фейки.
- `/api/sensors` отдаёт все данные, возраст каждого значения и флаг `stale` (данные старше 15 с).

**`index.html`**: JavaScript каждую секунду делает `fetch('/api/sensors')` и обновляет DOM, **страницу перезагружать не нужно**.
- Зелёная или красная точка показывает статус MQTT; пока данных нет, на карточке написано «No data yet»; в подвале счётчик ошибок.
- Используется `setTimeout` после ответа, а не `setInterval`, чтобы запросы не накладывались.
- Значения вставляются через `textContent`, поэтому HTML-инъекция с устройства невозможна.

**Проверено вживую** (локальный брокер + `fake_arduino.py`): приложение стартует без брокера, само подключается, когда брокер появляется, переподключается после его перезапуска, битый JSON отбрасывается и попадает в счётчик ошибок.

---

## Task 5. Тесты (43 шт., `python -m pytest -v`)

| Требование | Где проверяется |
|---|---|
| Обработка payload | `test_payload.py::test_valid_payloads` (12 форматов) |
| Хранение и чтение | `test_store.py` (update/get, копии, многопоточность: 8 потоков × 500) |
| Невалидные сообщения | `test_payload.py::test_invalid_payloads`, `test_mqtt_worker.py::test_malformed...` |
| Неподдерживаемые топики | `test_store.py::test_unsupported...`, `test_mqtt_worker.py::test_unsupported_topic_ignored` |
| Flask доступен | `test_web.py::test_index_page_available`, `test_health` |
| JSON API | `test_web.py::test_sensors_api_*`, `test_unknown_sensor_404_json` |
| Подключение и переподключение | `test_mqtt_worker.py::test_disconnect_and_reconnect` |

**Почему тестам не нужен брокер:** `MQTTWorker` получает `client_factory`, и тесты передают `FakeMQTTClient` из `conftest.py`, который никуда не подключается. Колбэки `_on_connect` и `_on_message` вызываются напрямую. Flask проверяется через `test_client()`, сеть не нужна.

---

## Task 6. GitHub и Docker

```bash
git init && git add -A && git commit -m "IoT dashboard"
git branch -M main
git remote add origin https://github.com/<you>/iot-dashboard.git
git push -u origin main
```
`Dockerfile`: python:3.12-slim, ставятся только runtime-зависимости, запуск от не-root пользователя, `HEALTHCHECK` на `/health`. `.dockerignore` не пускает в образ тесты и агента.

---

## Task 7. Jenkins

1. Jenkins → New Item → **Pipeline** → «Pipeline script from SCM» → Git → URL репозитория, ветка `*/main`, Script Path `Jenkinsfile`.
2. Jenkins должен иметь доступ к Docker (пользователь `jenkins` в группе `docker`).
3. Этапы `Jenkinsfile`:
   1. **Checkout**: `checkout scm`;
   2. **Syntax check**: `python -m compileall`;
   3. **Unit tests**: pytest во временном контейнере python:3.12-slim, отчёт JUnit;
   4. **Build**: `docker build -t iot-dashboard:<номер сборки>`;
   5. **Deploy**: удаляет старый контейнер и запускает новый на порту 5000;
   6. **Verify**: до 20 попыток запроса `/health`, при неудаче печатает логи и валит сборку.
4. **Автоматическое обнаружение изменений:** `pollSCM('H/2 * * * *')` проверяет GitHub каждые 2 минуты; это работает и в локальной сети. `githubPush()` запускает сборку мгновенно, если настроен вебхук `http://<jenkins>/github-webhook/` (нужен доступ к Jenkins из интернета).

---

## Task 8. Сценарий демонстрации
1. `python tools/mqtt_probe.py`: показать реальные данные Arduino.
2. `python agent/agent.py build-kb` и `query "..."`: показать работу RAG.
3. `python agent/agent.py develop --task dashboard`: генерация, тесты, исправление, вопрос «yes», push.
4. Jenkins сам запускает сборку: показать 6 зелёных этапов.
5. Открыть `http://<host>:5000`: живые данные, зелёная точка.
6. Выдернуть Wi-Fi у Arduino или остановить брокер: карточки помечаются STALE, точка красная. Вернуть всё — дашборд восстанавливается сам.

## Возможные вопросы на защите
- *Почему Lock, если есть GIL?* `count += 1` состоит из нескольких байткод-операций, и поток может переключиться между ними. GIL от этого не защищает.
- *Почему polling, а не WebSocket?* Обновления раз в секунду, polling проще и работает через любой прокси. SSE или WebSocket нужны, когда важны миллисекунды.
- *Что будет при битом сообщении?* `InvalidPayload` → счётчик ошибок, приложение продолжает работать, последнее хорошее значение остаётся на экране.
- *Почему подписка в on_connect?* После переподключения подписки теряются.
- *Зачем app factory?* Чтобы в тестах подставлять фейковые store и статус.
