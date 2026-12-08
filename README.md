# ДЗ 9 · Друга заява про довіру й рішення про суддю релізного гейта

**Головний документ:** [model-selection-recommendation.md](model-selection-recommendation.md). Вердикт: **не переїжджати**.

Локальний суддя **перевірено на `granite4:3b` станом на 2026-12-08**.

| Що здається | Де |
| --- | --- |
| Рекомендація, сім розділів | [model-selection-recommendation.md](model-selection-recommendation.md) |
| Друга заява (локальний суддя) | [judge-trust-statement.local.md](judge-trust-statement.local.md) |
| Перша заява (хмарний суддя, L09) | [judge-trust-statement.md](judge-trust-statement.md) |
| Калібрування локального судді, 41 кейс × 5 | [evals/reports/calibration-l09_labels-20261208T173453.json](evals/reports/calibration-l09_labels-20261208T173453.json) |
| Калібрування хмарного судді (L09) | [evals/reports/calibration-l09_labels-20261208T151606.json](evals/reports/calibration-l09_labels-20261208T151606.json) |
| Local Judge Configuration | [judge.local.env](judge.local.env) |
| Узагальнений шаблон | [model-selection-recommendation.template.md](model-selection-recommendation.template.md) |
| Контракт на одному кейсі, ціна релізного прогону | `evals/reports/calibration-l10_one-*.json`, `evals/reports/cost-release-*.json` |
| Набір (без змін після L09) | `evals/sets/l09_labels.jsonl` |

`reports/` є посиланням на `evals/reports/`, а `sets/l09_labels.jsonl` посиланням на набір у `evals/sets/`.

## Запуск

Потрібні Docker і Ollama з моделлю на `:11434`. Стенд PayPilot для калібрування не потрібен: суддя оцінює записані відповіді.

```bash
# Ollama: нативна або в Docker (так виконано тут)
docker run -d --name ollama -p 127.0.0.1:11434:11434 -v ollama:/root/.ollama ollama/ollama
docker exec ollama ollama pull granite4:3b

# калібрування локального судді (chain-ready)
JUDGE_MODEL=ollama:granite4:3b docker compose run --rm --entrypoint python eval tools/calibrate_run.py l09_labels

# порівняння двох суддів за правилом інтервалів
docker compose run --rm --entrypoint python eval tools/compare_judges.py \
  reports/calibration-l09_labels-20261208T151606.json reports/calibration-l09_labels-20261208T173453.json

# секунди й токени релізного прогону
docker compose run --rm --entrypoint python eval tools/measure_release.py
```

Налаштування судді беруться з `judge.local.env`. `.env` (не в репозиторії) і змінні командного рядка перекривають їх. Для хмарного судді задайте в `.env` `JUDGE_MODEL` і `ANTHROPIC_API_KEY` за зразком `.env.example`.

На Linux без Docker Desktop Ollama, відкрита лише на `127.0.0.1`, з контейнера не видна: опублікуйте порт на адресі шлюзу Docker.

## Що змінено в інструментах після L09

Основа: [alex-pancho/paypilot-l10-eval](https://github.com/alex-pancho/paypilot-l10-eval).

- `judge.py`: `JUDGE_FORMAT` (`schema` / `json` / `none`) з репозиторію L10; `rubric.v2` і `max_tokens` 2000 збережено з L09.
- `tools/calibrate_run.py`: версія L10 (час, `ERROR`, цитата) плюс `rubric_version`, усі вердикти прогонів, дайджест, режим і версія Ollama.
- `tools/measure_release.py`: новий, ціна релізного прогону.
- `docker-compose.yml`: підключає `judge.local.env`.

Решта (ранер, кейси гейта, рубрика) перенесена з [ДЗ 8](https://github.com/IKostiukova/paypilot-hw8) без змін.
