import json
import re
import os
from dashscope import Generation

class LegalElementsExtractor:
    def __init__(self, api_key=None):
        """
        初始化法律要素提取器
        
        Args:
            api_key (str): 阿里云DashScope API密钥
        """
        self.api_key = api_key or "sk-4144887c21f8437999f2c4b57764c8d4"  # 默认API密钥
        self.template_path = os.path.join(os.path.dirname(__file__), 'core_legal_prompt_template.txt')
        
    def create_prompt(self, case_text):
        """
        创建用于提取法律要素的提示词
        
        Args:
            case_text (str): 法律案例文本
            
        Returns:
            str: 构造的提示词
        """
        # 读取提示词模板
        try:
            with open(self.template_path, 'r', encoding='utf-8') as f:
                template = f.read()
        except FileNotFoundError:
            # 如果模板文件不存在，使用默认模板
            template = """你是一个专业的法律案例分析助手。你的任务是从用户提供的法律案例中提取以下4个核心法律要素，并以指定的JSON格式返回结果。

## 1. 纠纷原因
- 核心定义：引发案件的**具体侵权行为/法律关系争议**、当事人基础信息（身份+关联）、关键触发事件（时间+行为+证据）。
- 强制提取点：
  1. 原被告核心身份（如“品种权人”“侵权方”“股东”）及相互关系（如“品种权侵权纠纷中的原被告”）；
  2. 侵权行为具体表现（如“未经许可繁殖/销售XX品种，具体产品类型、数量、交易方式”）；
  3. 原告主张侵权的**关键证据**（如公证文书编号、检测报告结论、资金流向记录）；
  4. 原告额外主张（如“要求股东承担连带责任的具体理由，如财产混同、实际参与侵权”）。

## 2. 争议焦点
- 核心定义：双方在案件中**直接对立的具体主张**，需区分“原告主张+依据”“被告抗辩+理由”，且需关联“事实认定”或“法律适用”争议。
- 强制提取点：
  1. 每个争议焦点需对应“原告主张（含证据/法律依据）+被告抗辩（含反驳理由/证据）”；
  2. 需明确争议的核心维度（如“被诉品种与授权品种是否同一”“赔偿数额是否过高”“股东是否需担责”）；
  3. 若涉及法律适用争议（如“某法条是否适用于本案”），需列明双方对法条适用的不同观点。

## 3. 判决结果所依据的法条
- 核心定义：法院作出裁判时**直接引用且关联案件事实**的法律法规条款，需说明真实修订年份（如“2023年修订”），并说明“法条内容+在本案中的具体适用场景”。
- 强制提取点：
  1. 需列明“完整法条名称+具体条款号+条款核心内容”（如《中华人民共和国种子法》第二十八条第二款：“未经品种权人许可，不得生产、繁殖授权品种的繁殖材料”）；
  2. 需补充“该法条在本案中的适用逻辑”（如“依据此条认定被告‘繁殖销售XX瓶苗’的行为构成侵权”）；
  3. 若涉及司法解释，需同步列明“司法解释名称+条款+适用场景”。

## 4. 判决结果
- 核心定义：法院针对案件作出的**最终裁判内容**，需区分“一审/二审结果”，明确“责任主体+具体责任形式+履行要求”。
- 强制提取点：
  1. 需区分“一审判决结果”和“二审判决结果”（如“一审：被告停止侵权+赔偿15万；二审：驳回上诉，维持原判”）；
  2. 具体责任需拆解（如“停止侵权：明确停止的行为范围，如‘停止繁育、销售XX品种’；赔偿：明确金额构成，如‘经济损失14万+合理开支1万’”）；
  3. 需包含“驳回请求”的具体内容（如“驳回原告要求股东张某平、陈某库承担连带责任的诉讼请求”）；
  4. 若有诉讼费用承担，需列明“各方承担的费用金额”。

### 提取约束
1. 所有要素均需**对应案例原文具体内容**，不允许主观推测或补充案例外信息；
2. 每个要素的提取内容需“条理化”（可用短句分点，但禁止冗长），关键信息（如文书编号、金额、法条号）需精准无误；
3. 避免使用“可能”“大概”等模糊表述，需以案例中“法院认定事实”“当事人主张”为唯一依据。


优化逻辑：原提示词仅明确“要素名称”，未界定“提取什么细节”“如何对应案例事实”；优化后通过“强制提取点”给大模型明确的“提取框架”，通过“约束项”避免输出空洞内容，确保每个要素都能精准对应案例中的“具体行为、证据、法条、裁判内容”，直接命中法律要素的核心。

{case_text}

请严格按照以下JSON格式返回提取结果，未识别到的要素请留空字符串：

{{
  "纠纷原因": "",
  "争议焦点": "",
  "判决结果所依据的法条": "",
  "判决结果": ""
}}

请确保提取结果准确、完整，并严格按照指定格式返回。"""
        
        # 使用模板和案例文本构造提示词
        # 使用 %% 来转义大括号，避免与Python的format方法冲突
        template = template.replace("{", "{{").replace("}", "}}")
        # 然后替换我们想要的占位符
        template = template.replace("{{case_text}}", "{case_text}")
        prompt = template.format(case_text=case_text)
        return prompt
    
    def extract_elements(self, case_text):
        """
        从法律案例中提取4个核心法律要素
        
        Args:
            case_text (str): 法律案例文本
            
        Returns:
            dict: 包含提取的法律要素的字典
        """
        # 构造提示词
        prompt = self.create_prompt(case_text)
        
        # 构造消息
        messages = [
            {'role': 'system', 'content': 'You are a professional legal case analysis assistant.'},
            {'role': 'user', 'content': prompt}
        ]
        
        try:
            # 调用阿里云Qwen大模型
            response = Generation.call(
                api_key=self.api_key,
                model="qwen-turbo",
                messages=messages,
                result_format="message"
            )
            
            if response.status_code == 200:
                # 获取模型响应内容
                content = response.output.choices[0].message.content
                
                # 清理内容中的控制字符
                cleaned_content = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]', '', content)
                
                try:
                    # 尝试解析JSON
                    result = json.loads(cleaned_content)
                    return result
                except json.JSONDecodeError:
                    # 如果JSON解析失败，尝试修复格式问题
                    try:
                        # 查找JSON对象的开始和结束位置
                        start_idx = cleaned_content.find('{')
                        end_idx = cleaned_content.rfind('}')
                        if start_idx != -1 and end_idx != -1:
                            json_str = cleaned_content[start_idx:end_idx+1]
                            result = json.loads(json_str)
                            return result
                        else:
                            return {
                                "error": "无法解析JSON格式",
                                "raw_response": cleaned_content[:200]
                            }
                    except Exception as e:
                        return {
                            "error": f"JSON解析失败: {str(e)}",
                            "raw_response": cleaned_content[:200]
                        }
            else:
                return {
                    "error": "API调用失败",
                    "status_code": response.status_code,
                    "error_code": response.code,
                    "error_message": response.message
                }
                
        except Exception as e:
            return {
                "error": f"处理过程中发生错误: {str(e)}"
            }

def main():
    """主函数，用于测试法律要素提取功能"""
    # 创建提取器实例
    extractor = LegalElementsExtractor()
    
    # 获取用户输入
    print("=== 法律要素提取工具 ===")
    case_text = input("请输入法律案例文本: ")
    
    if not case_text.strip():
        # 使用默认示例
        case_text = """原告张三诉称，其于2023年1月在某电商平台购买了被告公司生产的智能手表，
        使用过程中发现手表存在质量问题，导致手腕过敏。原告要求被告退货退款并赔偿医疗费用1000元。
        被告辩称产品符合质量标准，原告过敏系个人体质问题，与产品无关。
        法院经审理查明，被告未能提供充分的产品质量检测报告，根据《消费者权益保护法》第24条，
        判决被告退货退款并赔偿原告医疗费用800元。"""
        print("\n使用默认示例案例...")
    
    # 提取法律要素
    print("\n正在提取法律要素...")
    result = extractor.extract_elements(case_text)
    
    # 输出结果
    print("\n提取的法律要素:")
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()