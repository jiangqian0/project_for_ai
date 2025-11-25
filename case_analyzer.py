# case_analyzer.py
import json
from legal_case_matcher import LegalCaseMatcher
from dashscope import Generation
import dashscope

class CaseAnalyzer:
    def __init__(self, cases_file):
        """
        初始化案例分析器
        :param cases_file: merged_cases_with_focus.json 路径
        """
        self.matcher = LegalCaseMatcher(cases_file)
        self.cases_file = cases_file

    def analyze_query(self, query_text, k=5):
        """
        分析用户查询，返回相似案例 + 案由分类总结
        """
        # Step 1: 找到最相似的 K 个案例
        similar_results = self.matcher.find_top_k_similar_cases(query_text, k=k)

        if not similar_results:
            return {
                "error": "未找到任何相似案例",
                "top_5_cases": [],
                "classification_summary": "无足够数据生成分类报告。"
            }

        # Step 2: 提取每个案例的「争议焦点」作为纠纷原因
        dispute_reasons = []
        top_5_cases = []

        for idx, result in enumerate(similar_results):
            case = result['case']
            input_data = case.get("input", {})
            focus = input_data.get("争议焦点", "").strip()
            plaintiff = input_data.get("法人", "").split("|")[0].strip() if "原告" in str(input_data.get("法人", "")) else "未知原告"
            defendant = input_data.get("法人", "").split("|")[1].strip() if "被告" in str(input_data.get("法人", "")) else "未知被告"

            if not focus:
                focus = "（争议焦点未提取）"

            dispute_reasons.append(focus)

            top_5_cases.append({
                "id": idx,
                "similarity": float(result['similarity']),
                "instruction": case.get("instruction", "N/A"),
                "plaintiff": plaintiff,
                "defendant": defendant,
                "dispute_focus": focus
            })

        # Step 3: 调用 Qwen 进行案由分类总结
        classification = self._classify_dispute_reasons(dispute_reasons)

        return {
            "top_5_cases": top_5_cases,
            "classification_summary": classification
        }

    def _classify_dispute_reasons(self, reasons_list):
        """
        调用通义千问对纠纷原因进行归类
        """
        if len(reasons_list) == 0:
            return "无法生成分类：没有可用的争议焦点。"

        all_text = "\n".join([f"{i+1}. {r}" for i, r in enumerate(reasons_list)])

        prompt = f"""
你是资深涉外法律专家，请对以下 {len(reasons_list)} 个案件的【争议焦点】进行归纳总结：

要求：
1. 归纳出 3~6 个主要案由类别（如“知识产权侵权”、“国际货物买卖合同违约”）
2. 每个类别下列出具体例子
3. 给出每类的大致占比或重要性排序
4. 最后给出简要的风险防范建议

格式如下：

---
### 案由分类报告

1. 【类别名】（占比/说明）
   - 示例1
   - 示例2

...

---
### 风险防范建议
- 建议1
- 建议2

---

以下是所有争议焦点：
{all_text}
"""

        try:
            response = Generation.call(
                model="qwen-turbo",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=1500
            )

            if response.status_code == 200:
                if hasattr(response.output, 'text'):
                    return response.output.text.strip()
                elif hasattr(response, 'text'):
                    return response.text.strip()
                else:
                    return "❌ 大模型返回内容无法解析"
            else:
                error_msg = getattr(response, 'message', '未知错误')
                return f"❌ 模型调用失败：{error_msg}"

        except Exception as e:
            return f"❌ 调用大模型时发生异常：{str(e)}"
