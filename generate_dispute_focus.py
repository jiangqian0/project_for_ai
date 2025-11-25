# generate_dispute_focus.py
import json
import os
import re
from qwen_chat import call_qwen_model  # 使用你已有的 Qwen 调用模块

PROMPT_TEMPLATE = """
你是一个专业法律助手，请根据以下法律案例信息，提炼出本案的【争议焦点】。

要求：
1. 只输出一句话，不超过 100 字
2. 明确指出双方在事实、法律适用或权利义务上的核心分歧
3. 不要解释，不要分点，不要加引号
4. 必须使用中文输出
5. 禁止输出任何英文单词或字母
6. 示例格式：原告主张被告未经授权使用其专利技术，构成侵权；被告否认存在技术相同性。

请基于以下内容进行分析：

---
自然人：{自然人}
法人：{法人}
客体：{客体}
行为：{行为}
知识产权：{知识产权}
法律主张：{法律主张}
判决结果：{output}
---

请用纯中文输出争议焦点：
"""

TRANSLATION_PROMPT = """
请将以下法律文本从英文翻译成中文，保持法律术语的准确性：

{text}

要求：
1. 专业准确地翻译法律内容
2. 保持法律术语的规范性
3. 输出纯中文，不要包含任何英文
4. 如果已经是中文或无需翻译，直接返回原内容

翻译结果：
"""

def extract_field_safe(data, key):
    """安全提取字段，避免 KeyError"""
    return data.get(key, "") or ""

def ensure_chinese(text):
    """确保文本是纯中文"""
    if not text:
        return text
    # 移除英文字母、数字和特殊符号，保留中文标点
    chinese_only = re.sub(r'[a-zA-Z0-9\-\_\+\=\*\.]', '', text)
    return chinese_only.strip()

def translate_to_chinese(text):
    """
    将英文法律文本翻译成中文
    """
    if not text or not contains_english(text):
        return text
    
    try:
        prompt = TRANSLATION_PROMPT.format(text=text)
        response = call_qwen_model(prompt)
        
        if isinstance(response, dict) and "error" in response:
            print(f"⚠️ 翻译失败，使用原文本: {response['error']}")
            return text
        
        translated = response.strip()
        # 清理翻译结果
        translated = re.sub(r'^翻译结果：', '', translated).strip()
        translated = re.sub(r'^中文：', '', translated).strip()
        
        print(f"🔤 翻译: {text[:50]}... -> {translated[:50]}...")
        return translated
        
    except Exception as e:
        print(f"⚠️ 翻译异常，使用原文本: {e}")
        return text

def contains_english(text):
    """检查文本是否包含英文字符"""
    if not text:
        return False
    return bool(re.search(r'[a-zA-Z]', text))

def translate_case_fields(input_data):
    """
    翻译案例中的各个字段
    """
    translated_data = {}
    
    # 需要翻译的字段列表
    fields_to_translate = [
        "自然人", "法人", "非法人组织", "客体", "行为", 
        "知识产权", "人身利益", "法律主张", "方式", "时间"
    ]
    
    for field in fields_to_translate:
        if field in input_data:
            original_text = input_data[field]
            if original_text and contains_english(original_text):
                translated_data[field] = translate_to_chinese(original_text)
            else:
                translated_data[field] = original_text
        else:
            translated_data[field] = ""
    
    return translated_data

def main():
    input_file = "merged_cases_with_focus.json"
    output_file = "merged_cases_Chinese_test_50.json"  # 修改输出文件名
    
    # 测试模式：只处理前50条
    TEST_MODE = True
    MAX_TEST_CASES = 50

    if not os.path.exists(input_file):
        print(f"❌ 找不到 {input_file}")
        return

    with open(input_file, "r", encoding="utf-8") as f:
        cases = json.load(f)

    # 测试模式：只取前50条
    if TEST_MODE:
        original_count = len(cases)
        cases = cases[:MAX_TEST_CASES]
        print(f"🧪 测试模式：只处理前 {len(cases)} 条数据（原数据共 {original_count} 条）")
    else:
        print(f"✅ 成功加载 {len(cases)} 个案例，开始翻译并生成争议焦点...")

    processed_cases = []
    for idx, case in enumerate(cases):
        try:
            input_data = case.get("input", {})
            
            # 第一步：翻译英文内容
            print(f"\n--- 案例 {idx+1}/{len(cases)} ---")
            print(f"🔄 翻译英文内容...")
            translated_data = translate_case_fields(input_data)
            
            # 第二步：提取翻译后的字段
            zyr = extract_field_safe(translated_data, "自然人")
            fr = extract_field_safe(translated_data, "法人")
            kt = extract_field_safe(translated_data, "客体")
            xw = extract_field_safe(translated_data, "行为")
            zscq = extract_field_safe(translated_data, "知识产权")
            flzs = extract_field_safe(translated_data, "法律主张")
            result = extract_field_safe(case, "output")
            
            # 如果判决结果包含英文，也翻译
            if result and contains_english(result):
                print(f"🔄 翻译判决结果...")
                result = translate_to_chinese(result)

            # 构造 prompt
            prompt = PROMPT_TEMPLATE.format(
                自然人=zyr,
                法人=fr,
                客体=kt,
                行为=xw,
                知识产权=zscq,
                法律主张=flzs,
                output=result
            )

            # 第三步：生成争议焦点
            print(f"🎯 生成争议焦点...")
            response = call_qwen_model(prompt)
            if isinstance(response, dict) and "error" in response:
                raise Exception(response["error"])

            # 清洗输出
            focus = response.strip().strip('"').strip("'").replace('\n', '').strip()
            
            # 确保纯中文
            focus = ensure_chinese(focus)
            
            if len(focus) < 10:
                focus = "双方就某一法律权利或义务的成立与否存在争议"

            # 更新input数据，使用翻译后的内容
            updated_input = translated_data.copy()
            updated_input["争议焦点"] = focus
            
            # 更新案例
            case["input"] = updated_input

            print(f"✅ 完成")
            print(f"📝 争议焦点: {focus}")

            processed_cases.append(case)

        except Exception as e:
            print(f"❌ 案例 {idx} 处理失败: {e}")
            # 保留原案例，但不添加争议焦点
            processed_cases.append(case)
            continue

    # 保存结果
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(processed_cases, f, ensure_ascii=False, indent=2)

    print(f"\n🎉 测试完成！")
    print(f"📊 处理案例: {len(processed_cases)} 个")
    print(f"📄 已保存至: {output_file}")
    
    # 统计信息
    success_count = sum(1 for case in processed_cases 
                       if case.get("input", {}).get("争议焦点"))
    print(f"✅ 成功生成争议焦点: {success_count} 个")
    print(f"❌ 失败案例: {len(processed_cases) - success_count} 个")
    
    # 显示前几个案例的翻译效果
    print(f"\n📋 前3个案例预览:")
    for i, case in enumerate(processed_cases[:3]):
        input_data = case.get("input", {})
        focus = input_data.get("争议焦点", "未生成")
        print(f"案例 {i+1}: {focus}")

if __name__ == "__main__":
    main()