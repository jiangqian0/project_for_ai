# services/data_loader.py

import json
import os

def load_cases_with_causes(json_path=None):
    """
    加载争议焦点数据，优先使用 merged_cases_with_focus.json
    """
    # 明确候选路径（不再包含 merged_cases.json）
    candidates = [
        json_path,
        "merged_cases_with_focus.json",   # 👈 主数据库
        "./merged_cases_with_focus.json"
    ]

    print("🔍 查找案例文件...")
    for path in candidates:
        if path and os.path.exists(path):
            print(f"✅ 找到文件: {path}")
            resolved_path = path
            break
    else:
        # 没找到任何文件
        available = [f for f in os.listdir(".") if f.endswith(".json") and "merge" in f.lower()]
        raise FileNotFoundError(
            f"❌ 找不到 merged_cases_with_focus.json\n"
            f"当前目录可用 JSON 文件: {available}"
        )

    with open(resolved_path, 'r', encoding='utf-8') as f:
        try:
            data = json.load(f)
            if isinstance(data, dict):
                data = [data]
            elif not isinstance(data, list):
                raise ValueError("JSON 必须是数组")
        except Exception as e:
            raise ValueError(f"❌ 解析失败 {resolved_path}: {e}")

    result = []
    for idx, case in enumerate(data):
        cause = str(case.get("input", {}).get("争议焦点", "")).strip()
        if not cause:
            continue
        result.append({
            "id": str(idx),
            "cause": cause,
            "case": case
        })

    print(f"✅ 成功加载 {len(result)} 条‘争议焦点’用于风险分析")
    return result
