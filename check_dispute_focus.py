# check_dispute_focus.py
import json

with open("merged_cases.json", "r", encoding="utf-8") as f:
    cases = json.load(f)

print(f"共 {len(cases)} 个案例\n")

for i in range(min(5, len(cases))):  # 查看前5个
    case = cases[i]
    focus = case["input"].get("争议焦点", "❌ 无此字段")
    print(f"案例 {i} 的争议焦点:\n{focus}\n{'-'*50}")
