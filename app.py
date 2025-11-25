import re
from flask import Flask, render_template, request, jsonify
import json
import os
import requests
from qwen_chat import extract_legal_elements
from legal_case_matcher import LegalCaseMatcher
from legal_elements_extractor import LegalElementsExtractor
import logging
logger = logging.getLogger(__name__)


# ================== 风险语义匹配模块预检 ==================
EXTRA_MODULES_AVAILABLE = False
try:
    from services.data_loader import load_cases_with_causes  # 关键依赖检查
    EXTRA_MODULES_AVAILABLE = True
    print("✅ services 模块可访问，风险分析功能启用")
except ImportError as e:
    print(f"❌ 模块加载失败: {e}")
    print("⚠️ 提示：若无需风险分析，请忽略此警告")
    EXTRA_MODULES_AVAILABLE = False

# ================== 工具函数 ==================
def sanitize_dict(data):
    """递归清洗非法字符"""
    if isinstance(data, dict):
        return {k: sanitize_dict(v) for k, v in data.items()}
    elif isinstance(data, list):
        return [sanitize_dict(item) for item in data]
    elif isinstance(data, str):
        cleaned = re.sub(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', '', data)
        cleaned = cleaned.replace('“', '"').replace('”', '"')
        cleaned = cleaned.replace('‘', "'").replace('’', "'")
        return cleaned
    else:
        return data


# ========== 定义文件名 ==========
NEW_MERGED_FILE = "merged_cases_with_focus.json"
dir_path = os.path.dirname(os.path.realpath(__file__))
json_path = os.path.join(dir_path, NEW_MERGED_FILE)

print(f"📁 项目根目录: {dir_path}")
print(f"📄 正在使用案例文件: {NEW_MERGED_FILE}")

# 加载主匹配器
matcher = None
extractor = None
if os.path.exists(json_path):
    try:
        matcher = LegalCaseMatcher(json_path)
        extractor = LegalElementsExtractor()
        print("✅ 主案例匹配器加载成功")
    except Exception as e:
        print(f"❌ 加载 LegalCaseMatcher 失败: {e}")
else:
    print(f"❌ 找不到文件: {json_path}")


# ========== 创建 Flask 实例 ==========
app = Flask(__name__)

# ========== 全局变量：风险分析引擎 ==========
analyzer = None  # 延迟初始化


@app.before_request
def initialize_analyzer():
    global analyzer

    # 已经初始化过就跳过
    if analyzer is not None:
        return

    # 检查是否具备基础模块
    if not EXTRA_MODULES_AVAILABLE:
        print("⚠️ risk_analyzer 功能禁用（缺少 services 模块）")
        return

    print(f"🔧 正在尝试初始化 RiskAnalyzer，加载 {NEW_MERGED_FILE} ...")

    try:
        from risk_analyzer import RiskAnalyzer
        analyzer = RiskAnalyzer(NEW_MERGED_FILE)
        print(f"✅ 风险分析引擎初始化成功！共 {len(analyzer.cases_with_causes)} 条案例可用于风险匹配")
    except Exception as e:
        print(f"❌ 风险引擎初始化失败（不影响主功能）: {e}")
        import traceback
        traceback.print_exc()


@app.route('/')
def index():
    return render_template('rich_web_demo.html')


@app.route('/api/analyze', methods=['POST'])
def analyze_case():
    try:
        data = request.json
        case_text = data.get('case_text', '')
        if not case_text.strip():
            return jsonify({'error': '案例文本不能为空'}), 400

        raw_elements = extract_legal_elements(case_text)
        elements = raw_elements if isinstance(raw_elements, dict) else json.loads(sanitize_dict(raw_elements))

        core_elements = extractor.extract_elements(case_text) if extractor else {}

        query_parts = [f"{k}: {v}" for k, v in elements.items() if v and k != "error"]
        query_text = "\n".join(query_parts) or case_text

        similar_cases = []
        if matcher:
            similar_cases = matcher.find_top_k_similar_cases(query_text, k=5)

        cleaned_cases = []
        for result in similar_cases:
            case = result['case']
            input_data = case.get('input', {})
            cleaned_input = {}

            if '法人' in input_data:
                lines = input_data['法人'].split('\n')[:2]
                cleaned_lines = []
                for line in lines:
                    line = line.strip().lstrip('[1][2]').strip('" ')
                    if line: cleaned_lines.append(line)
                cleaned_input['法人'] = ' '.join(cleaned_lines)

            if '客体' in input_data:
                lines = input_data['客体'].split('\n')[:3]
                cleaned_lines = []
                for line in lines:
                    line = line.strip().lstrip('[1][2][3]').strip('" ')
                    if line: cleaned_lines.append(line)
                cleaned_input['客体'] = ' '.join(cleaned_lines[:2])

            cleaned_cases.append({
                'similarity': round(result['similarity'] * 100, 2),
                'instruction': case.get('instruction', 'N/A'),
                'input': cleaned_input
            })

        judgment_prediction = predict_judgment(case_text)

        return jsonify(sanitize_dict({
            'elements': elements,
            'core_elements': core_elements,
            'similar_cases': cleaned_cases,
            'judgment_prediction': judgment_prediction
        }))
    except Exception as e:
        return jsonify({'error': f'处理失败: {str(e)}'}), 500


def predict_judgment(case_text):
    try:
        prompt = f"请预测判决结果：\n\n{case_text}\n\n给出详细分析："
        response = requests.post(
            'http://localhost:11434/api/generate',
            json={'model': 'lora-qwen-model:latest', 'prompt': prompt, 'stream': False},
            timeout=60
        )
        if response.status_code == 200:
            return response.json().get('response', '无法生成')
        return f"模型错误: {response.status_code}"
    except Exception as e:
        return f"调用失败: {str(e)}"


# ================== 税务计算 ==================
@app.route('/api/calculate_tax', methods=['POST'])
@app.route('/api/calculate_tax', methods=['POST'])
def calculate_tax():
    try:
        data = request.json
        rev_map = {1: 50000, 2: 200000, 3: 400000, 4: 750000, 5: 1500000}
        sal_map = {1: 3000, 2: 7500, 3: 20000, 4: 40000}

        revenue = rev_map[data.get('revenue_range')]
        dom_rev = rev_map[data.get('domestic_revenue')]
        salary = sal_map[data.get('salary_range')]
        tax_type = data.get('taxpayer_type')

        corp_tax = revenue * 0.7 * 0.2
        vat = dom_rev * (0.03 if tax_type == 1 else 0.13 * 0.4)
        wth = max(0, salary - 8000) * (0.03 if salary <= 10000 else 0.10)
        total = corp_tax + vat + wth

        return jsonify({
            'corporate_tax': round(corp_tax, 2),
            'vat_amount': round(vat, 2),
            'withholding_tax': round(wth, 2),
            'total_tax': round(total, 2),
            'annual_revenue': revenue,
            'monthly_salary': salary,
            'domestic_revenue': dom_rev
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500
# ================== 分类报告 ==================
@app.route('/api/classification')
def get_classification():
    try:
        with open("classification_result.md", "r", encoding="utf-8") as f:
            content = f.read()
        return {"classification": content}
    except Exception as e:
        return {"classification": "暂无分类数据"}


# ================== 风险搜索（仅调度）==================
@app.route('/api/similarity_search', methods=['POST'])
def similarity_search():
    if analyzer is None:
        print("⚠️ /api/similarity_search 被调用，但 analyzer 未初始化（可能被禁用或加载失败）")
        return jsonify({"error": "风险分析引擎未就绪"}), 500

    try:
        data = request.json
        query = data.get('query', '').strip()

        if not query:
            return jsonify({'error': '请输入查询内容'}), 400

        result = analyzer.analyze(query)
        return jsonify(sanitize_dict(result))

    except Exception as e:
        print(f"❌ 风险分析调用失败: {e}")
        return jsonify({"error": str(e)}), 500


# ================== 启动服务 ==================
if __name__ == '__main__':
    print("\n🚀 正在启动法律类案匹配系统...")
    if not os.path.exists(NEW_MERGED_FILE):
        print(f"❌ 错误：找不到 {NEW_MERGED_FILE}")
    else:
        app.run(debug=False, host='0.0.0.0', port=5000)
