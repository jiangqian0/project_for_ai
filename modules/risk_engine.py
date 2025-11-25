# modules/risk_engine.py
from typing import List, Dict
import re
import json
from services.similarity_matcher import CauseSimilarityMatcher
from services.data_loader import load_cases_with_causes
from modules.classifier import classify_causes_by_llm
from modules.case_formatter import format_case_description


class RiskAnalysisEngine:
    """
    风险语义分析引擎
    - 只对外暴露 analyze(query) 方法
    - 内部封装：匹配、排序、格式化、分类
    """

    def __init__(self, cases_file: str = "merged_cases_with_focus.json"):
        self.cases_with_causes = load_cases_with_causes(cases_file)
        self.matcher = CauseSimilarityMatcher(self.cases_with_causes)

    def analyze(self, query: str, top_k=5) -> dict:
        """
        分析用户输入的业务场景，返回完整风险报告
        """
        try:
            # Step 1: 查找所有相似纠纷原因
            matches = self.matcher.find_similar(query, threshold=0.0)
            matched_count = len(matches)

            if not matches:
                return {
                    "matched_count": 0,
                    "top_5_cases": [],
                    "classification": {"categories": [], "other_reasons": []},
                    "query": query
                }

            # Step 2: 构建全量案例详情（用于后续复用）
            full_case_list = []
            cause_to_item = {}

            for m in matches:
                raw_case = self.cases_with_causes[m["id"]]["case"]
                input_data = raw_case.get("input", {})

                item = {
                    "id": m["id"],
                    "similarity": round(m["similarity"] * 100, 2),
                    "plaintiff": input_data.get("原告", "某企业"),
                    "defendant": input_data.get("被告", "中国公司"),
                    "instruction": raw_case.get("instruction", "判定是否违规"),
                    "cause": m["cause"]
                }

                # 提取产品名称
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
                item["product_involved"] = product_involved

                # 生成自然语言描述
                description = format_case_description(item)
                item["description"] = description

                full_case_list.append(item)
                cause_to_item[m["cause"]] = item

            # Step 3: 高风险推荐 → 取 top-5
            sorted_cases = sorted(full_case_list, key=lambda x: x["similarity"], reverse=True)
            top_5_cases = sorted_cases[:5]

            # Step 4: 案由分类 → 使用全部
            all_causes = [m["cause"] for m in matches]
            classification_raw = classify_causes_by_llm(all_causes)

            enhanced_categories = []
            for cat in classification_raw.get("categories", []):
                examples_enhanced = []
                for ex in cat.get("examples", []):
                    matched = next((item for c, item in cause_to_item.items() if ex in c), None)
                    if matched:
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
            for reason in classification_raw.get("other_reasons", []):
                matched = next((item for c, item in cause_to_item.items() if reason in c), None)
                if matched:
                    other_enhanced.append({
                        "id": matched["id"],
                        "description": matched["description"]
                    })

            # Step 5: 返回统一结果
            result = {
                "matched_count": matched_count,
                "top_5_cases": top_5_cases,
                "classification": {
                    "categories": enhanced_categories,
                    "other_reasons": other_enhanced
                },
                "query": query
            }
            return result

        except Exception as e:
            print(f"❌ 风险分析失败: {e}")
            return {
                "error": str(e),
                "matched_count": 0,
                "top_5_cases": [],
                "classification": {"categories": [], "other_reasons": []},
                "query": query
            }
