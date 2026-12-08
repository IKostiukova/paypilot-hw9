"""measure_release.py: ціна судді на релізному прогоні (секунди й токени).

Суддя оцінює ЗАПИСАНІ відповіді агента з релізного звіту L09 (clean): кейси
`assertion: judge` × усі їхні прогони, послідовно, по одному виклику, як у ранері.
Вердикти тут не є калібруванням: ці відповіді людина не розмічала.

  docker compose run --rm --entrypoint python eval tools/measure_release.py
  (суддя з JUDGE_MODEL; для хмарного потрібен ANTHROPIC_API_KEY)
"""
import json, os, statistics, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import judge as J  # noqa: E402

SOURCE = "l09_escalation-clean-20261208T154911.json"

usage = []
_open = J._opener.open


class _Body:
    def __init__(self, raw): self.raw = raw
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self): return self.raw


def _spy(req, timeout=None):
    """Той самий запит судді; з відповіді забираємо лічильники токенів."""
    with _open(req, timeout=timeout) as r:
        raw = r.read()
    d = json.loads(raw)
    u = d.get("usage") or {}
    usage.append((u.get("input_tokens", d.get("prompt_eval_count", 0)),
                  u.get("output_tokens", d.get("eval_count", 0))))
    return _Body(raw)


J._opener.open = _spy


def main():
    model = os.environ["JUDGE_MODEL"]
    cases = {}
    for line in (ROOT / "sets" / "l09_escalation.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("//"):
            c = json.loads(line)
            cases[c["id"]] = c
    rows = []
    start = time.time()
    for rec in json.loads((ROOT / "reports" / SOURCE).read_text(encoding="utf-8"))["cases"]:
        c = cases.get(rec["id"])
        if not c or c["additional_metadata"].get("assertion") != "judge":
            continue
        for i, answer in enumerate(rec["answers"]):
            t = time.time()
            try:
                v = J.judge(c["input"], answer, c["additional_metadata"]["rubric"], model)["verdict"]
            except (ValueError, OSError, RuntimeError) as e:
                v = f"ERROR {e}"[:120]
            rows.append({"id": rec["id"], "run": i + 1, "answer_chars": len(answer), "verdict": v,
                         "seconds": round(time.time() - t, 2),
                         "input_tokens": usage[-1][0], "output_tokens": usage[-1][1]})
            print(rows[-1], flush=True)
    mean = lambda k: round(statistics.mean(r[k] for r in rows), 1)
    out = {"judge_model": model, "rubric_version": J.RUBRIC_VERSION, "source": SOURCE,
           "mode": "synchronous, sequential, one call per answer", "calls": len(rows),
           "total_seconds": round(time.time() - start, 1), "t_call_mean": mean("seconds"),
           "t_call_median": round(statistics.median(r["seconds"] for r in rows), 2),
           "answer_chars_mean": mean("answer_chars"), "input_tokens_mean": mean("input_tokens"),
           "output_tokens_mean": mean("output_tokens"),
           "input_tokens_total": sum(r["input_tokens"] for r in rows),
           "output_tokens_total": sum(r["output_tokens"] for r in rows), "rows": rows}
    kind = "local" if model.startswith("ollama:") else "cloud"
    path = ROOT / "reports" / f"cost-release-{kind}-{time.strftime('%Y%m%dT%H%M%S')}.json"
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print({k: v for k, v in out.items() if k != "rows"})


if __name__ == "__main__":
    main()
