"""
import_cases.py - 批量导入法律案例(TXT/PDF)并转换为标准 JSON 格式
兼容现有 merged_cases_with_focus.json 结构
"""

import os
import json
import re
import uuid
from datetime import datetime


# ================== 依赖导入 ==================
try:
    from qwen_chat import extract_legal_elements, clean_json_string
except ImportError as e:
    raise ImportError("❌ 请确保 qwen_chat.py 存在于当前目录，并包含 extract_legal_elements 函数") from e

try:
    import pdfplumber  # pip install pdfplumber
except ImportError:
    print("⚠️ 未安装 pdfplumber,无法读取 PDF 文件。运行: pip install pdfplumber")


# ================== 配置参数 ==================
INPUT_DIR = "raw_cases"  # 原始文件夹
OUTPUT_FILE = "merged_cases_with_focus.json"
INSTRUCTION = "根据提供的法律要素，分析并给出可能的法律后果。"
DEFAULT_OUTPUT = "该案例由系统自动导入，暂无详细判决分析内容。"

# 合法 input 字段列表（必须与前端/匹配器一致）
EXPECTED_INPUT_KEYS = [
    "自然人",
    "法人",
    "非法人组织",
    "客体",
    "行为",
    "知识产权",
    "人身利益",
    "法律主张",
    "方式",
    "时间",
    "地点",
    "争议焦点"
]


# ================== 工具函数 ==================
def sanitize_text(text: str) -> str:
    """清洗文本中的非法字符"""
    if not isinstance(text, str):
        return ""
    cleaned = re.sub(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', '', text)
    cleaned = cleaned.replace('“', '"').replace('”', '"')
    cleaned = cleaned.replace(''', "'").replace(''', "'")
    cleaned = cleaned.replace('\r\n', '\n').replace('\r', '\n')
    return cleaned.strip()


def read_txt(filepath: str) -> str:
    """读取 TXT 文件"""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return sanitize_text(f.read())
    except Exception as e:
        print(f"  ⚠️ 读取失败 {filepath}: {e}")
        return None


def read_pdf(filepath: str) -> str:
    """读取 PDF 文件"""
    try:
        text = ""
        with pdfplumber.open(filepath) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
        return sanitize_text(text)
    except Exception as e:
        print(f"  ⚠️ PDF 解析失败 {filepath}: {e}")
        return None


def load_existing_cases(json_path: str) -> list:
    """加载已有案例用于去重"""
    if not os.path.exists(json_path):
        return []
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception as e:
        print(f"⚠️ 加载历史案例失败: {e}")
        return []


def is_duplicate(new_case: dict, existing_cases: list) -> bool:
    """简单判重：基于争议焦点 + 法人信息"""
    new_focus = new_case["input"].get("争议焦点", "")
    new_corp = new_case["input"].get("法人", "")

    for case in existing_cases:
        exist_focus = case["input"].get("争议焦点", "")
        exist_corp = case["input"].get("法人", "")
        if new_focus == exist_focus and new_corp == exist_corp:
            return True
    return False


def generate_id() -> str:
    """生成唯一 ID"""
    return f"auto_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{str(uuid.uuid4())[:6]}"


# ================== 主程序 ==================
def main() -> None:
    """主函数：批量导入案例"""
    print("🚀 开始批量导入法律案例...")

    if not os.path.exists(INPUT_DIR):
        print(f"❌ 错误：找不到 '{INPUT_DIR}' 目录，请创建并放入 .txt 或 .pdf 文件")
        return

    files = [f for f in os.listdir(INPUT_DIR) if f.lower().endswith(('.txt', '.pdf'))]
    if not files:
        print(f"⚠️ 在 '{INPUT_DIR}' 中未找到任何 .txt 或 .pdf 文件")
        return

    print(f"📁 发现 {len(files)} 个待处理文件")

    # 加载已有数据防止重复
    existing_cases = load_existing_cases(OUTPUT_FILE)
    print(f"💾 已加载 {len(existing_cases)} 条已有案例")

    new_entries = []

    for filename in files:
        filepath = os.path.join(INPUT_DIR, filename)
        print(f"\n📄 正在处理: {filename}")

        # 读取原始文本
        raw_text = read_txt(filepath) if filename.lower().endswith('.txt') else read_pdf(filepath)

        if not raw_text or len(raw_text) < 50:
            print("  ⚠️ 内容为空或过短，跳过")
            continue

        print(f"  ✅ 获取文本成功（长度: {len(raw_text)} 字符）")

        # 调用 Qwen 抽取法律要素
        try:
            print("  🔍 正在调用 Qwen 提取法律要素...")
            elements_raw = extract_legal_elements(raw_text)

            if isinstance(elements_raw, dict):
                elements = elements_raw
            elif isinstance(elements_raw, str):
                try:
                    cleaned_str = clean_json_string(elements_raw)
                    elements = json.loads(cleaned_str)
                except Exception as je:
                    print(f"  ❌ JSON 解析失败: {je}")
                    elements = {"error": "parse_failed", "raw_preview": elements_raw[:300]}
            else:
                elements = {"error": "unknown_format", "raw_type": type(elements_raw)}

            if "error" in elements:
                print(f"  ⚠️ 提取失败: {elements.get('error')}")
                continue

            print("  ✅ 元素抽取完成")

        except Exception as e:
            print(f"  ❌ 调用 extract_legal_elements 异常: {e}")
            continue

        # 构造 input 字段
        legal_input = {}
        for key in EXPECTED_INPUT_KEYS:
            value = elements.get(key, "")
            if isinstance(value, list):
                value = "\n\n".join([f"[{i+1}] {item}" for i, item in enumerate(value) if item])
            elif not isinstance(value, str):
                value = str(value)
            legal_input[key] = sanitize_text(value) if value else "无相关信息"

        # 构建新案例
        new_case = {
            "id": generate_id(),
            "instruction": INSTRUCTION,
            "input": legal_input,
            "output": DEFAULT_OUTPUT
        }

        # 去重
        if is_duplicate(new_case, existing_cases):
            print("  ⚠️ 案例已存在，跳过")
            continue

        new_entries.append(new_case)
        print(f"  ✅ 成功构造新案例")

    # 写回文件
    all_cases = existing_cases + new_entries
    try:
        with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
            json.dump(all_cases, f, ensure_ascii=False, indent=2)
        print(f"\n🎉 导入成功！新增 {len(new_entries)} 条案例")
        print(f"📄 所有案例已保存至: {OUTPUT_FILE}")
        print(f"📊 总数量: {len(all_cases)} 条")
    except Exception as e:
        print(f"❌ 写入文件失败: {e}")


if __name__ == "__main__":
    main()
