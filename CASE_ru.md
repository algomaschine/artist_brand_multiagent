# Практический кейс: мультиагентный пайплайн «UA Creative Pack» (Nexters/GDEV‑like)

## 1) Какую задачу решал пайплайн
В игровых командах (UA/маркетинг/арт/продукт) один из самых дорогих этапов — **путь от идеи ивента до запуска теста креатива**:
- составить бриф для художников,
- написать варианты рекламного текста под каналы,
- проверить комплаенс/бренд‑гайд,
- собрать план эксперимента и завести задачу в трекере,
- синхронизировать команды (Slack).

Цель решения: **автоматизировать подготовку “пакета запуска”** — единый артефакт, который можно сразу прикрепить к Jira/Confluence и отправить в чат. Это ускоряет запуск тестов и снижает ручной труд.

## 2) Архитектура (агенты, роли, взаимодействие)

### Оркестрация
Пайплайн реализован как **DAG‑оркестратор**:
- узлы с зависимостями (deps)
- параллельные слои (например, brief и copygen параллельно)
- наблюдаемость (trace.json)
- budget/limits (MAX_NEW_TOKENS, MAX_RUN_SECONDS)
- ретраи/backoff на внешних вызовах

### RAG (контекст из документов)
**TinyRAG**:
- индексирует `brand_guidelines.md`
- retrieval top‑k по косинусной близости
- embeddings через **HuggingFace Inference API** (feature-extraction)

### Агенты
**MetricsAgent**
- читает `ad_history.csv`
- формирует explainable сигналы (лучший CPI канал, диапазон CTR), которые подмешиваются в генерацию.

**BriefAgent (prompt_version=v2)**
- генерирует **арт‑бриф** (композиция/персонажи/UI callouts/text zones/do&don’t)
- использует retrieved chunks из гайдов.

**CopyGenAgent (prompt_version=v2)**
- генерирует **8 вариантов** короткого ad copy под Meta/TikTok
- учитывает гайды + performance signals.

**ComplianceAgent (prompt_version=v2)**
- LLM‑проверка по гайдам
- + детерминированный guardrail scan (бан‑фразы “guaranteed/100%/best game”).

**ExperimentPlannerAgent (prompt_version=v2)**
- формирует **A/B план** (гипотеза/матрица/KPI/sample size/rollout rule)
- создает JSON‑payload под Jira issue.

**IntegrationsAgent (prompt_version=v2)**
- формирует Slack payload и (опционально) отправляет в webhook
- демонстрирует границу интеграции (в проде это реальные Slack/Jira REST вызовы).

**EvaluationAgent**
- делает **оценку и ранжирование** вариантов (длина, наличие hook/CTA, бан‑фразы, ALL CAPS)
- возвращает top‑3 для быстрого запуска теста.

**ReporterAgent**
- собирает единый deliverable `output_report.md`.

### Human-in-the-loop (HITL)
Опциональный режим `--human_review`:
- сохраняет `review_packet.json` (top‑3 + статус guardrails) для процесса “approve → launch”.

## 3) Основная сложность
Главная сложность — сделать систему **устойчивой и полезной для команд**, а не «просто LLM‑ответ»:
1) **Контроль качества**: комплаенс + guardrails + ранжирование.
2) **Контекст**: RAG по бренд‑гайдам (результат в стиле компании).
3) **Интеграции**: структурированные payload’ы (Jira/Slack), а не только текст.
4) **Оркестрация**: DAG + параллельность для скорости и предсказуемости.
5) **Наблюдаемость**: trace по каждому узлу/агенту.

## 4) Результат и эффект (с измеримым результатом)
### Артефакты результата
- `output_report.md` — готовый пакет для UA/Art
- `trace.json` — тайминги/события
- `review_packet.json` — HITL пакет на аппрув
- `diagram_architecture.png` / `diagram_sequence.png` / `diagram_dag.png` — схемы

### Эффект для команд (прикладной)
- сокращение времени подготовки “идея → тест” с десятков минут/часов до минут
- снижение числа итераций на комплаенсе
- рост throughput UA (больше тестов в единицу времени)
- меньше контекст‑свитчинга: единый формат брифа и результата

## 5) Как запустить
```bash
cd job-search/nexters_multiagent_case
python main.py --concept "Guild War Weekend" --hook "PvP Arena" --lang en --assets_dir .
python main.py --concept "Guild War Weekend" --hook "PvP Arena" --lang en --assets_dir . --human_review
python render_diagrams.py --out_dir .
```

## 6) Как включить реальные открытые модели
```bash
export HF_TOKEN="..."
export HF_TEXT_MODEL="google/flan-t5-large"
export HF_EMBED_MODEL="sentence-transformers/all-MiniLM-L6-v2"
```
