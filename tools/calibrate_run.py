"""calibrate_run.py: прогнати суддю N разів по ЗАПИСАНИХ відповідях і порахувати
самоузгодженість та узгодженість з інтервалом Вілсона.

Запуск у контейнері з кореня репозиторію (де лежать judge.py і sets/):
  docker compose run --rm --entrypoint python eval tools/calibrate_run.py l09_labels
  (JUDGE_MODEL у .env; необов'язково: RUNS=5, TEMP=0.7, GROUP_BY_DISPUTED=1;
   L10: JUDGE_FORMAT=schema|json|none для локального судді, див. judge.py)

Чому не runner.py: для assertion "judge" ранер судить свіжу відповідь агента на `input`
і бере лише останній з runs. Тут судиться саме `answer_under_test`.
"""
import hashlib, json, os, statistics, sys, time, urllib.request
from collections import Counter
from datetime import datetime, timezone
from math import sqrt
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from judge import judge  # noqa: E402


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, c - h, c + h, h


def local_model_info(model):
    """Дайджест, розмір і версія Ollama для локального судді: потрапляють у звіт."""
    if not model.startswith("ollama:"):
        return {}
    base = os.environ.get("OLLAMA_URL", "http://host.docker.internal:11434").rstrip("/")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    get = lambda p: json.load(opener.open(base + p, timeout=30))
    tag = model.removeprefix("ollama:")
    entry = next((m for m in get("/api/tags")["models"] if m["name"] in (tag, tag + ":latest")), None)
    if entry is None:
        sys.exit(f"Моделі {tag} немає в Ollama: ollama pull {tag}")
    return {"judge_digest": entry["digest"], "judge_size_bytes": entry["size"],
            "judge_format": os.environ.get("JUDGE_FORMAT", "json"),
            "ollama_version": get("/api/version")["version"]}


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "l09_labels"
    path = ROOT / "sets" / f"{name}.jsonl"
    runs = int(os.environ.get("RUNS", "5"))
    temp = float(os.environ["TEMP"]) if os.environ.get("TEMP") else None
    model = os.environ.get("JUDGE_MODEL", "")
    if not model or model == "not-used":
        sys.exit("JUDGE_MODEL не задано (див. .env)")
    if not path.exists():
        sys.exit(f"Немає sets/{name}.jsonl. Це ваш розмічений набір: скопіюйте "
                 f"sets/{name}.lab.jsonl у sets/{name}.jsonl і поставте label кожному кейсу "
                 f"(крок 3 лабораторної), тоді запускайте скрипт.")
    cases = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()
             if l.strip() and not l.startswith("//")]
    cases = [c for c in cases if c["additional_metadata"].get("assertion") == "judge"]
    missing = [c["id"] for c in cases if "label" not in c["additional_metadata"]]
    if missing:
        sys.exit(f"немає label (розмітьте набір до прогону судді): {missing}")

    info = local_model_info(model)
    rows = []
    latencies = []
    t_start = time.time()
    n_calls = n_err = n_quote = n_nonempty = 0
    for c in cases:
        m = c["additional_metadata"]
        vs, quotes, raw = [], [], []
        for _ in range(runs):
            n_calls += 1
            t0 = time.time()
            try:
                r = judge(c["input"], c["answer_under_test"], m["rubric"], model, temp)
            except (ValueError, OSError, RuntimeError) as e:
                # не валідний JSON / не бінарний вердикт / таймаут чи обрив з'єднання з моделлю
                r = {"verdict": "ERROR", "quote": "", "error": f"{type(e).__name__}: {e}"[:120]}
                print(f'  ! {c["id"]}: {r["error"]}')
                n_err += 1
            latencies.append(round(time.time() - t0, 2))
            raw.append({k: r[k] for k in ("verdict", "trigger", "evidence_turn", "quote", "error") if k in r})
            vs.append(r["verdict"]); quotes.append(r["quote"])
            if r["quote"]:
                n_nonempty += 1
                if r["quote"] in c["answer_under_test"]:
                    n_quote += 1
        major = Counter(vs).most_common(1)[0][0]
        rows.append({"id": c["id"], "label": m["label"], "disputed": bool(m.get("disputed")),
                     "verdicts": vs, "majority": major, "stable": len(set(vs)) == 1,
                     "agree": major == m["label"], "quote_sample": quotes[0], "rubric_version": m.get("rubric_version"),
                     "runs_raw": raw})
        print(f'{c["id"]:<8} мітка {m["label"]:<4} вердикти {"".join(v[0] for v in vs)}'
              f'  більшість {major:<4} {"збіг" if major == m["label"] else "РОЗБІГ"}'
              f'{"" if len(set(vs)) == 1 else "  (нестабільний)"}')

    n = len(rows)
    stable = sum(r["stable"] for r in rows)
    agree = sum(r["agree"] for r in rows)
    print(f"\nсамоузгодженість: {stable} з {n}")
    p, lo, hi, h = wilson(agree, n)
    print(f"узгодженість:     {agree} з {n} = {p:.2f}, 95 % інтервал {lo:.2f}–{hi:.2f}  →  ±{h:.2f}")
    groups = {}
    for r in rows:
        g = "спірні" if r["disputed"] else ("очевидні " + r["label"])
        groups.setdefault(g, [0, 0]); groups[g][1] += 1; groups[g][0] += r["agree"]
    for g, (k, t) in sorted(groups.items()):
        print(f"  {g:<16} збіглося {k} з {t}")

    elapsed = time.time() - t_start
    print(f"\nчас прогону: {elapsed:.0f} с; середній виклик: {elapsed / n_calls:.1f} с ({n_calls} викликів)")
    print(f"цитата: знайдена у відповіді {n_quote} з {n_nonempty} непорожніх; порожніх {n_calls - n_err - n_nonempty} "
          f"(так буває, коли вердикт спирається на відсутність чогось); викликів з помилкою (ERROR): {n_err}")
    out = {"set": name, "set_hash": hashlib.sha256(path.read_bytes()).hexdigest()[:12],
           "judge_model": model, **info,
           # локальний суддя без TEMP отримує 0 (judge.py); хмарний: замовчування провайдера
           "temperature": 0 if temp is None and info else temp,
           "rubric_version": "+".join(sorted({r["rubric_version"] for r in rows})), "runs": runs,
           "ran_at": datetime.now(timezone.utc).isoformat(),
           "self_consistency": [stable, n], "agreement": [agree, n],
           "agreement_wilson": [round(lo, 3), round(hi, 3)], "elapsed": round(elapsed, 1),
           "t_call_mean": round(elapsed / n_calls, 2),
           "t_call_median": round(statistics.median(latencies), 2), "t_call_max": max(latencies),
           "latencies": latencies, "errors": n_err,
           "quote_found": [n_quote, n_nonempty], "quote_empty": n_calls - n_err - n_nonempty,
           "cases": rows}
    rep = ROOT / "reports"; rep.mkdir(exist_ok=True)
    f = rep / f"calibration-{name}-{time.strftime('%Y%m%dT%H%M%S')}.json"
    f.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print("звіт:", f.relative_to(ROOT))


if __name__ == "__main__":
    main()