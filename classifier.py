# classifier.py
from qwen_chat import call_qwen_model
import json
import re


def find_outermost_json_object(text):
    """
    安全查找最外层的 { ... } JSON 对象（支持字符串内 {}）
    """
    start = None
    stack = 0
    in_string = False
    escape = False
    for i, c in enumerate(text):
        if escape:
            escape = False
            continue
        if c == '\\':
            escape = True
            continue
        if c == '"' and not escape:
            in_string = not in_string
            continue
        if in_string:
            continue
        if c == '{':
            if stack == 0:
                start = i
            stack += 1
        elif c == '}':
            stack -= 1
            if stack == 0 and start is not None:
                return text[start:i+1]
    return None


def find_outermost_json_array(text):
    """
    安全查找最外层的 [ ... ] 数组
    """
    start = None
    stack = 0
    in_string = False
    escape = False
    for i, c in enumerate(text):
        if escape:
            escape = False
            continue
        if c == '\\':
            escape = True
            continue
        if c == '"' and not escape:
            in_string = not in_string
            continue
        if in_string:
            continue
        if c == '[':
            if stack == 0:
                start = i
            stack += 1
        elif c == ']':
            stack -= 1
            if stack == 0 and start is not None:
                return text[start:i+1]
    return None


BATCH_CLASSIFY_PROMPT = """
你是一个资深跨境法律专家，请根据以下一组“纠纷原因”文本，完成三项任务：

### 任务一：归纳案由类别
将语义相近的纠纷归为一类，每个类别需包含：
- name: 类别名称（如“知识产权侵权”）
- description: 【新增】该类别的【具体风险说明】，要求：
    - 明确指出中国企业在出海过程中常见的具体违规行为；
    - 指出涉及的主要国家/地区法规依据（如欧盟CE指令、美国FCC认证等）；
    - 说明可能引发的实际后果（如下架、罚款金额、诉讼赔偿、账户冻结）；
    - 禁止使用“可能存在”“一般情况”等模糊表述。
- examples: 属于该类别的原始“纠纷原因”文本（必须原文输出）

### 任务二：无法归类的内容放入“其他原因”
- other_reasons: 列表形式存放无法归入以上类别的原始文本

### 输入内容（共 {count} 条纠纷原因）：
{reasons_text}

### 输出格式必须为 JSON，形如：
{{
  "categories": [
    {{
      "name": "技术标准不符",
      "description": "中国卖家出口电子设备至欧盟时未提供CE认证，违反《低电压指令 2014/35/EU》，导致产品被海关扣留并处以货值30%罚款。",
      "examples": [
        "LED灯具无CE标志被德国市场监管部门查处",
        "蓝牙耳机未通过FCC射频检测遭亚马逊下架"
      ]
    }}
  ],
  "other_reasons": [
    "客户因汇率波动拒绝付款"
  ]
}}
请严格遵守上述格式，不要添加额外文字。只返回JSON，不要有任何前缀说明。
"""


def classify_causes_by_llm(causes_list: list) -> dict:
    """
    调用 LLM 对纠纷原因进行分类，返回结构化结果
    支持 description 和 error recovery
    """
    if not causes_list:
        return {"categories": [], "other_reasons": []}

    reasons_text = "\n".join([f"{i+1}. {c}" for i, c in enumerate(causes_list)])
    prompt = BATCH_CLASSIFY_PROMPT.format(count=len(causes_list), reasons_text=reasons_text)

    print("🔍 正在调用 Qwen 进行批量案由分类...")
    response = call_qwen_model(prompt)

    # 处理调用失败
    if isinstance(response, dict) and "error" in response:
        print("❌ LLM 调用失败:", response)
        return fallback_classify_with_description(causes_list)

    raw_text = str(response).strip()

    try:
        # 清洗控制字符
        cleaned = re.sub(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', '', raw_text)
        cleaned = cleaned.strip()

        # 去除 Markdown 代码块包裹
        cleaned = re.sub(r'^\s*```[a-zA-Z]*\s*\n?', '', cleaned, flags=re.MULTILINE)
        cleaned = re.sub(r'\n?```\s*$', '', cleaned, flags=re.MULTILINE)

        if not cleaned:
            raise ValueError("清洗后内容为空")

        # 提取 JSON
        json_str = find_outermost_json_object(cleaned) or find_outermost_json_array(cleaned)
        if not json_str:
            raise ValueError(f"无法提取有效JSON结构。\nCleaned预览: {cleaned[:200]}...")

        result = json.loads(json_str)

        # 标准化输出
        categories = []
        for cat in result.get("categories", []):
            if not isinstance(cat, dict) or "name" not in cat or "examples" not in cat:
                continue
            desc = str(cat.get("description") or "该类别的法律风险尚未详细说明。").strip()
            examples = [str(ex).strip() for ex in cat["examples"] if isinstance(ex, (str, int)) and str(ex).strip()]
            if examples:
                categories.append({
                    "name": str(cat["name"]).strip(),
                    "description": desc,
                    "examples": examples
                })

        other_reasons = [
            str(item).strip() for item in result.get("other_reasons", [])
            if isinstance(item, (str, int)) and str(item).strip()
        ]

        return {
            "categories": categories,
            "other_reasons": other_reasons
        }

    except Exception as e:
        print("❌ JSON解析失败，启用回退策略:", str(e))
        return fallback_classify_with_description(causes_list)


def fallback_classify_with_description(causes_list):
    """
    基于规则的回退分类器
    """
    rules = {
        "知识产权侵权": {
            "keywords": ["专利", "商标", "版权", "著作权", "外观", "设计", "抄袭", "仿冒", "侵权"],
            "desc": "中国卖家未经授权使用他人注册商标或复制外观设计，在欧美平台易被权利人投诉，导致店铺冻结、货物没收及赔偿诉讼。"
        },
        "合同履行争议": {
            "keywords": ["合同", "违约", "付款", "交货", "定金", "解除", "履行", "延迟", "未发货"],
            "desc": "因国际物流延误或沟通不畅造成交货超期，境外买方依据当地商法主张违约赔偿，部分案例被判退还预付款并支付罚金。"
        },
        "海关与进出口合规": {
            "keywords": ["海关", "清关", "扣留", "申报", "出口", "进口", "许可证", "税号", "EORI"],
            "desc": "货物缺少目的国强制认证（如CE、FCC、KC）或申报信息不实，被边境机构拦截，产生高额滞港费甚至销毁货物。"
        },
        "产品质量与消费者投诉": {
            "keywords": ["质量", "退货", "差评", "客户投诉", "功能不符", "虚假宣传", "材料不合格"],
            "desc": "产品实物与网页描述严重不符，或存在安全隐患，触发消费者集体索赔或监管机构调查，影响品牌声誉。"
        },
        "平台规则处罚": {
            "keywords": ["亚马逊", "eBay", "速卖通", "下架", "封店", "平台处罚", "Listing", "review"],
            "desc": "违反电商平台政策（如刷单、盗图、侵权），导致商品下架、资金冻结，严重者永久关闭账户。"
        },
        "数据隐私与网络安全": {
            "keywords": ["GDPR", "个人信息", "数据泄露", "用户信息", "Cookie", "隐私政策"],
            "desc": "未经用户同意收集欧洲消费者数据，违反GDPR规定，最高可被处以全球年收入4%的罚款。"
        }
    }

    categorized = {}
    other = []

    for c in causes_list:
        c_str = str(c)
        assigned = False
        for name, config in rules.items():
            if any(kw in c_str for kw in config["keywords"]):
                if name not in categorized:
                    categorized[name] = {
                        "name": name,
                        "description": config["desc"],
                        "examples": []
                    }
                categorized[name]["examples"].append(c_str)
                assigned = True
                break
        if not assigned:
            other.append(c_str)

    return {
        "categories": list(categorized.values()),
        "other_reasons": other
    }

