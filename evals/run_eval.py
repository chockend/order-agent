import json
import time
from pathlib import Path

import httpx

BASE_URL = "http://127.0.0.1:8000"
CASES_PATH = Path(__file__).resolve().parent / "cases.json"


def check_case(case: dict, reply: str):
    reasons = []

    # 1. 必含词：少一个就扣分
    for kw in case.get("must_contain", []):
        if kw not in reply:
            reasons.append(f"缺少必含词: {kw}")

    # 2. 任选词：列表非空时，至少命中一个
    any_words = case.get("must_any", [])
    if any_words:
        hit = False
        for kw in any_words:
            if kw in reply:
                hit = True
                break
        if not hit:
            reasons.append(f"未命中任一关键词: {any_words}")

    # 3. 禁词：出现任何一个就扣分
    for kw in case.get("must_not_contain", []):
        if kw in reply:
            reasons.append(f"命中禁词: {kw}")

    return len(reasons) == 0, reasons


def main():
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    run_id = int(time.time())

    passed_count = 0
    done_count = 0
    total_cost = 0.0

    with httpx.Client(timeout=60.0, trust_env=False) as client:
        for case in cases:
            payload = {
                "session_id": f"eval-{run_id}-{case['id']}",
                "message": case["message"],
            }

            start = time.perf_counter()
            try:
                resp = client.post(f"{BASE_URL}/chat", json=payload)
                resp.raise_for_status()
                reply = resp.json()["reply"]
            except Exception as e:
                print(f"[ERR] {case['id']} 请求失败: {e}")
                continue

            cost = time.perf_counter() - start
            done_count += 1
            total_cost += cost

            ok, reasons = check_case(case, reply)
            if ok:
                passed_count += 1
                print(f"[PASS] {case['id']} ({cost:.2f}s)")
            else:
                print(f"[FAIL] {case['id']} ({cost:.2f}s) -> {reasons}")
                print(f"       实际回复: {reply}")

    total = len(cases)
    avg_cost = total_cost / done_count if done_count else 0.0
    pass_rate = passed_count / total if total else 0.0
    print("-" * 40)
    print(f"通过: {passed_count}/{total} ({pass_rate:.1%})")
    print(f"平均耗时: {avg_cost:.2f}s (成功响应 {done_count}/{total} 题)")


if __name__ == "__main__":
    main()