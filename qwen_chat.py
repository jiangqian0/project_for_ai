# qwen_chat.py - 法律要素提取模块（已全面增强：支持 clean JSON 输出）
import os
import json
import re
from dashscope import Generation
from legal_case_matcher import LegalCaseMatcher


def call_qwen_model(prompt, api_key=None):
    """
    调用通义千问模型，返回纯净可解析的字符串或 dict 错误对象
    """
    if api_key is None:
        api_key = "sk-4144887c21f8437999f2c4b57764c8d4"  # 替换为你的密钥

    messages = [
        {'role': 'system', 'content': 'You are a helpful assistant.'},
        {'role': 'user', 'content': prompt}
    ]

    print("📨 正在发送请求到 Qwen Turbo...")
    try:
        response = Generation.call(
            api_key=api_key,
            model="qwen-turbo",
            messages=messages,
            result_format="message"
        )

        if response.status_code == 200:
            content = response.output.choices[0].message.content.strip()
            print("🟢 模型返回成功")
            print("📝 原始响应预览:\n", repr(content[:300]) + ("..." if len(content) > 300 else ""))
            return content  # ← 返回原始字符串，由调用方负责清洗和解析
        else:
            error_msg = (f"HTTP返回码：{response.status_code}\n"
                        f"错误码：{response.code}\n"
                        f"错误信息：{response.message}\n"
                        f"参考文档：https://help.aliyun.com/zh/model-studio/error-code")
            print("❌ API 调用失败:", error_msg)
            return {"error": error_msg}

    except Exception as e:
        print("❌ 调用模型时发生异常:", str(e))
        return {"error": f"调用模型时发生异常: {str(e)}"}


def clean_json_string(text):
    """
    深度清洗文本中的非法字符和格式错误，确保能被 json.loads() 正确解析
    支持从包含 ```json 的 Markdown 文本中提取真实 JSON
    """
    if not isinstance(text, str):
        return text

    print("🔍 开始清洗 JSON 字符串...")
    print("📥 原始内容 (repr):", repr(text[:400]))

    # 第一步：移除所有 ASCII 控制字符（\x00-\x1F 和 \x7F），保留常见空白符
    cleaned = re.sub(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', '', text)
    cleaned = cleaned.strip()

    # 第二步：替换中文标点为英文
    replacements = {
        '“': '"', '”': '"',
        '‘': "'", '’': "'",
        '。': '.', '，': ',',
        '：': ':', '；': ';',
        '（': '(', '）': ')',
        '【': '[', '】': ']',
        '《': '<', '》': '>',
        '——': '-', '…': '...',
    }
    for cn, en in replacements.items():
        cleaned = cleaned.replace(cn, en)

    # 第三步：去除可能的 Markdown 代码块包裹
    # 匹配 ```json ... ``` 或 ``` ... ```
    code_block_pattern = r'^\s*```[a-zA-Z]*\s*\n?(.*?)\n?```\s*$'
    match = re.search(code_block_pattern, cleaned, re.DOTALL | re.MULTILINE)
    if match:
        print("✂️ 检测到 Markdown 代码块，正在提取内部内容...")
        cleaned = match.group(1).strip()

    # 第四步：查找最外层 JSON 对象或数组
    start_brace = cleaned.find('{')
    end_brace = cleaned.rfind('}')
    start_bracket = cleaned.find('[')
    end_bracket = cleaned.rfind(']')

    # 优先尝试对象 {}
    if start_brace != -1 and end_brace != -1 and end_brace > start_brace:
        candidate = cleaned[start_brace:end_brace + 1]
    # 再尝试数组 []
    elif start_bracket != -1 and end_bracket != -1 and end_bracket > start_bracket:
        candidate = cleaned[start_bracket:end_bracket + 1]
    else:
        print("❌ 未找到有效的 JSON 结构")
        return text  # 返回原始文本备用

    print(f"📄 提取出的 JSON 片段:\n{candidate}")
    return candidate


def extract_legal_elements(case_text):
    """
    从法律案例中提取核心法律要素
    
    Args:
        case_text (str): 法律案例文本
    
    Returns:
        dict: 包含提取的法律要素的字典
    """
    # 读取提示词模板
    try:
        with open('legal_prompt_template.txt', 'r', encoding='utf-8') as f:
            prompt_template = f.read()
    except FileNotFoundError:
        print("❌ 找不到提示词模板文件 legal_prompt_template.txt")
        return {"error": "找不到提示词模板文件 legal_prompt_template.txt"}

    # 构造完整的消息
    user_content = f"{prompt_template}\n\n请分析以下法律案例:\n{case_text[:2000]}"  # 截断防超长
    messages = [
        {'role': 'system', 'content': 'You are a helpful assistant.'},
        {'role': 'user', 'content': user_content}
    ]

    print("🧠 正在调用 Qwen 提取法律要素...")
    try:
        response = Generation.call(
            api_key="sk-4144887c21f8437999f2c4b57764c8d4",
            model="qwen-turbo",
            messages=messages,
            result_format="message"
        )

        if response.status_code == 200:
            content = response.output.choices[0].message.content
            print("📥 模型返回长度:", len(content))

            # 使用统一清洗函数
            cleaned_content = clean_json_string(content)

            try:
                result = json.loads(cleaned_content)
                print("✅ JSON 解析成功")
                return result
            except json.JSONDecodeError as e:
                print(f"❌ JSON 解析失败: {e}")
                print("🛠️ 尝试降级处理...")

                # 再次尝试提取
                start = cleaned_content.find('{')
                end = cleaned_content.rfind('}')
                if start != -1 and end != -1:
                    json_str = cleaned_content[start:end+1]
                    try:
                        result = json.loads(json_str)
                        print("✅ 修复后解析成功")
                        return result
                    except:
                        pass

                # 最终失败
                return {
                    "error": "无法解析JSON",
                    "raw_response_preview": cleaned_content[:300],
                    "parse_error": str(e)
                }

        else:
            print(f"❌ API调用失败: {response.status_code}, {response.message}")
            return {
                "error": "API调用失败",
                "status_code": response.status_code,
                "error_code": response.code,
                "error_message": response.message
            }

    except Exception as e:
        print(f"❌ 调用模型时发生异常: {str(e)}")
        return {"error": f"调用模型时发生异常: {str(e)}"}


def main():
    """测试主函数"""
    print("=== 法律案例要素提取与匹配 ===")
    case_text = input("请输入法律案例文本: ")
    result = extract_legal_elements(case_text)
    print("\n🔹 提取的法律要素:")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    
    # === 案例匹配功能 ===
    print("\n=== 法律案例匹配 ===")
    try:
        matcher = LegalCaseMatcher('merged_cases.json')
        
        # 准备查询文本
        query_parts = []
        for key, value in result.items():
            if value and key != "error":
                query_parts.append(f"{key}: {value}")
        query_text = "\n".join(query_parts) or case_text
        
        print("🔍 正在查找最相似的案例...")
        top_cases = matcher.find_top_k_similar_cases(query_text, k=5)
        
        print("\n📌 最相似的5个案例:")
        for i, result_item in enumerate(top_cases):
            case = result_item['case']
            similarity = result_item['similarity']
            print(f"\n案例 {i+1} (相似度: {similarity:.4f}):")
            print(f"  指令: {case.get('instruction', 'N/A')}")
            
            input_data = case.get('input', {})
            if '法人' in input_data:
                lines = input_data['法人'].split('\n')[:2]
                cleaned = []
                for line in lines:
                    line = line.strip()
                    if line.startswith('[1]') or line.startswith('[2]'):
                        line = line[3:].strip()
                    if line.startswith('"') and line.endswith('"'):
                        line = line[1:-1]
                    cleaned.append(line)
                print(f"  法人: {' '.join(cleaned)}")
            
            if '客体' in input_data:
                lines = input_data['客体'].split('\n')[:3]
                cleaned = []
                for line in lines:
                    line = line.strip()
                    if any(line.startswith(f"[{i}]") for i in [1,2,3]):
                        line = line[3:].strip()
                    if line.startswith('"') and line.endswith('"'):
                        line = line[1:-1]
                    cleaned.append(line)
                if len(cleaned) > 2:
                    cleaned = cleaned[:2]
                print(f"  客体: {' '.join(cleaned)}")
                
    except Exception as e:
        print(f"❌ 案例匹配出错: {e}")


if __name__ == '__main__':
    main()

    # 可选：测试用例
    # test_case = "原告张三诉称，其于2023年1月1日在北京市朝阳区某商场购买了被告北京某某科技有限公司生产的智能手表，该手表存在质量问题，导致其手腕过敏。张三要求被告退货并赔偿医疗费用1000元。"
    # print("🧪 运行测试案例...")
    # result = extract_legal_elements(test_case)
    # print(json.dumps(result, ensure_ascii=False, indent=2))
