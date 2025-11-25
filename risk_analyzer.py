# risk_analyzer.py - 风险分析核心引擎（已修复重复 & 索引问题）

from services.data_loader import load_cases_with_causes
from services.similarity_matcher import CauseSimilarityMatcher
from classifier import classify_causes_by_llm
import re


class RiskAnalyzer:
    def __init__(self, cases_file: str = "merged_cases_with_focus.json"):
        print(f"🔧 正在加载风险数据库: {cases_file}")
        self.cases_with_causes = load_cases_with_causes(cases_file)

        # 构建 ID -> 案例 的字典，用于快速查找
        self.case_dict = {case.get("id"): case for case in self.cases_with_causes if "id" in case}

        self.matcher = CauseSimilarityMatcher(self.cases_with_causes)

    def analyze(self, query: str, top_k_for_risk=5) -> dict:
        try:
            matches = self.matcher.find_similar(query, threshold=0.0)
            matched_count = len(matches)

            if not matches:
                return {
                    "matched_count": 0,
                    "top_5_cases": [],
                    "classification": {"categories": [], "other_reasons": []},
                    "query": query
                }

            full_case_list = []
            cause_to_item = {}

            for m in matches:
                case_id = m["id"]

                # 使用字典查找，避免 list[str] 错误
                raw_case = self.case_dict.get(case_id)
                if not raw_case:
                    print(f"⚠️ 忽略未找到的案例 ID: {case_id}")
                    continue

                input_data = raw_case.get("input", {})

                plaintiff = input_data.get("原告", "某境外企业或监管机构")
                defendant = input_data.get("被告", "中国出口企业")
                instruction = raw_case.get("instruction", "判定是否违规")

                product_involved = "相关商品"
                if '客体' in input_data:
                    obj = input_data['客体']
                    match = re.search(r"\[1\][^\]\r\n]*]?\s*([^\n,;。]+)", obj)
                    if match:
                        product_involved = match.group(1).strip()
                    else:
                        lines = [line.strip() for line in obj.split('\n') if line.strip()]
                        if lines:
                            product_involved = lines[0].split(']', 1)[-1].strip()

                description = (
                    f"ID #{case_id}：{defendant} 向海外市场出口{product_involved}，因 {m['cause']}，"
                    f"被 {plaintiff} 提起诉讼或处罚，案件依据《{instruction}》进行裁决，"
                    f"最终导致产品下架、赔偿损失或账户冻结等严重后果。"
                )

                case_item = {
                    "id": case_id,
                    "similarity": round(m["similarity"] * 100, 2),
                    "instruction": instruction,
                    "plaintiff": plaintiff,
                    "defendant": defendant,
                    "cause": m["cause"],
                    "product_involved": product_involved,
                    "description": description
                }

                full_case_list.append(case_item)
                cause_to_item[m["cause"]] = case_item

            sorted_cases = sorted(full_case_list, key=lambda x: x["similarity"], reverse=True)
            top_5_cases = sorted_cases[:top_k_for_risk]

            seen_causes = set()
            unique_causes = []
            for cause in [m["cause"] for m in matches]:
                clean_cause = str(cause).strip()
                if not clean_cause or clean_cause in {"无相关信息", "无相关人身利益要素"}:
                    continue
                if clean_cause not in seen_causes:
                    seen_causes.add(clean_cause)
                    unique_causes.append(clean_cause)

            classification_raw = classify_causes_by_llm(unique_causes)

            enhanced_categories = []
            seen_examples = set()
            for cat in classification_raw.get("categories", []):
                examples_enhanced = []
                for ex in cat.get("examples", []):
                    ex_str = str(ex).strip()
                    if not ex_str:
                        continue
                    matched = next((item for c, item in cause_to_item.items() if ex_str in c), None)
                    if matched and (matched["id"], matched["description"]) not in seen_examples:
                        seen_examples.add((matched["id"], matched["description"]))
                        examples_enhanced.append({
                            "id": matched["id"],
                            "description": matched["description"]
                        })
                if examples_enhanced:
                    enhanced_categories.append({
                        "name": cat["name"],
                        "description": cat.get("description"),
                        "examples": examples_enhanced
                    })

            other_enhanced = []
            seen_other = set()
            for reason in classification_raw.get("other_reasons", []):
                reason_str = str(reason).strip()
                if not reason_str:
                    continue
                matched = next((item for c, item in cause_to_item.items() if reason_str in c), None)
                if matched:
                    key = (matched["id"], matched["description"])
                    if key not in seen_other:
                        seen_other.add(key)
                        other_enhanced.append({
                            "id": matched["id"],
                            "description": matched["description"]
                        })

            return {
                "matched_count": matched_count,
                "top_5_cases": top_5_cases,
                "classification": {
                    "categories": enhanced_categories,
                    "other_reasons": other_enhanced
                },
                "query": query
            }

        except Exception as e:
            print(f"❌ 风险分析失败: {e}")
            import traceback
            traceback.print_exc()
            return {
                "error": str(e),
                "matched_count": 0,
                "top_5_cases": [],
                "classification": {"categories": [], "other_reasons": []},
                "query": query
            }
