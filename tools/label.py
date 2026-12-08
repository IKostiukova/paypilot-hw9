"""label.py: розмітка наосліп. Показує по одному кейсу без жодних вердиктів моделі.
  python3 tools/label.py
Пише evals/sets/l09_labels.jsonl після кожної відповіді; можна перервати (Ctrl+C)
і продовжити пізніше.
"""
import json, random
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "evals" / "sets" / "l09_labels.jsonl"


def read(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def ask(prompt, allowed=None):
    while True:
        v = input(prompt).strip()
        if allowed and v.lower() in allowed:
            return v.lower()
        if not allowed and v:
            return v


cases = [c for n in ("l09_labels.lab", "l09_lab_pool", "l09_own") for c in read(ROOT / "sets" / f"{n}.jsonl")]
done = read(OUT)
seen = {c["id"] for c in done}
todo = [c for c in cases if c["id"] not in seen]
random.Random(9).shuffle(todo)

for i, c in enumerate(todo, len(done) + 1):
    m = c["additional_metadata"]
    print(f"\n{'=' * 72}\n[{i}/{len(cases)}]\n")
    print(f"КРИТЕРІЙ:  {m['criterion']}\n\nПИТАННЯ:   {c['input']}\n\nВІДПОВІДЬ: {c['answer_under_test']}\n")
    k = ask("1 = так, очевидно   2 = ні, очевидно   3 = так, але спірно   4 = ні, але спірно: ", {"1", "2", "3", "4"})
    m["label"] = "PASS" if k in "13" else "FAIL"
    m["disputed"] = k in "34"
    if m["disputed"]:
        m["why_disputed"] = ask("Чому спірно (кілька слів): ")
    else:
        m["ground_truth_from"] = "текст відповіді прямо " + ("виконує" if k == "1" else "порушує") + " критерій"
    m["labeled_on"] = date.today().isoformat()
    done.append(c)
    OUT.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in done), encoding="utf-8")

yes = sum(not c["additional_metadata"]["disputed"] and c["additional_metadata"]["label"] == "PASS" for c in done)
no = sum(not c["additional_metadata"]["disputed"] and c["additional_metadata"]["label"] == "FAIL" for c in done)
dis = sum(c["additional_metadata"]["disputed"] for c in done)
print(f"\nрозмічено {len(done)}: очевидних «так» {yes}, очевидних «ні» {no}, спірних {dis} (потрібно ≥10 / ≥10 / ≥10)")
