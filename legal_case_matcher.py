# legal_case_matcher.py
import json
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np
import re

class LegalCaseMatcher:
    def __init__(self, cases_file):
        """
        初始化匹配器
        :param cases_file: 包含法律案例的JSON文件路径
        """
        self.cases_file = cases_file
        self.cases = []
        self.case_texts = []
        self.vectorizer = TfidfVectorizer(
            tokenizer=self._simple_chinese_tokenize,
            max_features=10000,
            stop_words=None,  # 不使用停用词列表（避免过滤掉关键术语）
            ngram_range=(1, 2),  # 使用 unigram 和 bigram
            min_df=1,
            max_df=0.95
        )
        self.case_vectors = None
        
        self._load_cases()
        if not self.cases:
            raise ValueError(f"从 {cases_file} 中未加载到任何有效案例")
            
        self._prepare_texts()
        self._vectorize_texts()

    def _load_cases(self):
        """
        从JSON文件加载案例数据（支持数组或多个独立对象）
        """
        try:
            with open(self.cases_file, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                
                # 尝试作为标准 JSON 数组加载
                try:
                    cases = json.loads(content)
                    if isinstance(cases, dict):
                        cases = [cases]
                    self.cases = cases
                    return
                except json.JSONDecodeError:
                    pass

                # 否则尝试提取多个 { ... } 对象
                case_pattern = r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}'
                matches = re.findall(case_pattern, content, re.DOTALL)
                for match in matches:
                    try:
                        case = json.loads(match)
                        self.cases.append(case)
                    except:
                        continue
        except Exception as e:
            raise IOError(f"无法读取案例文件 {self.cases_file}: {e}")

    def _clean_text(self, text):
        """
        清理文本中的干扰格式
        """
        if not isinstance(text, str):
            return ""
        
        # 移除 [1], [2] 等编号
        text = re.sub(r'\[\d+\]\s*', '', text)
        # 移除引号
        text = re.sub(r'["“”]', '', text)
        # 移除 | 角色：...
        text = re.sub(r'\|\s*角色：[^,\n}]*', '', text)
        # 移除换行符并压缩空格
        text = re.sub(r'\s+', ' ', text)
        return text.strip()

    def _simple_chinese_tokenize(self, text):
        """
        简单中文分词（按字切分 + 常见双字词保留）
        可替换为 jieba 分词（pip install jieba）
        """
        # 基础按字切分
        chars = list(text)
        tokens = chars.copy()
        
        # 添加常见双字组合（可扩展）
        words_2 = ['专利', '侵权', '商标', '合同', '违约', '原告', '被告', 
                  '法人', '自然人', '客体', '行为', '判决', '赔偿', '证据']
        for word in words_2:
            if word in text:
                tokens.append(word)
                
        return tokens if tokens else ['unknown']

    def _prepare_texts(self):
        """
        准备用于计算相似度的文本
        """
        self.case_texts = []
        for case in self.cases:
            text_parts = []

            # instruction
            if case.get('instruction'):
                text_parts.append(self._clean_text(case['instruction']))

            # input 字段
            input_data = case.get('input', {})
            for key, value in input_data.items():
                if isinstance(value, str) and value.strip():
                    cleaned = self._clean_text(value)
                    if len(cleaned) > 5:
                        text_parts.append(f"{key}{cleaned}")  # 关键：合并字段名+内容

            # output
            if case.get('output'):
                text_parts.append(self._clean_text(case['output']))

            # 组合全文
            full_text = ' '.join(text_parts).strip()
            if not full_text:
                full_text = "法律案例通用模板 默认文本"
                
            self.case_texts.append(full_text)

        # 安全检查
        if not self.case_texts:
            self.case_texts = ["默认法律案例文本"]

    def _vectorize_texts(self):
        """
        向量化文本数据
        """
        try:
            self.case_vectors = self.vectorizer.fit_transform(self.case_texts)
        except Exception as e:
            print(f"❌ 向量化失败: {e}")
            # 回退策略
            self.case_vectors = np.eye(len(self.case_texts))  # 单位矩阵作为占位

    def find_top_k_similar_cases(self, query_text, k=5):
        """
        根据余弦相似度找到最相似的K个案例
        :param query_text: 查询文本
        :param k: 返回的案例数量
        :return: 最相似的K个案例及其相似度分数
        """
        if not query_text.strip():
            query_text = "通用法律查询"

        # 清洗查询文本
        cleaned_query = self._clean_text(query_text)
        
        # 向量化查询文本
        try:
            query_vector = self.vectorizer.transform([cleaned_query])
            similarities = cosine_similarity(query_vector, self.case_vectors).flatten()
        except Exception as e:
            print(f"⚠️ 相似度计算失败: {e}")
            similarities = np.random.rand(len(self.cases))  # 回退随机排序

        # 获取最相似的K个案例的索引
        top_k_indices = np.argsort(similarities)[::-1][:k]
        
        # 构建结果
        results = []
        for i in top_k_indices:
            results.append({
                'case': self.cases[i],
                'similarity': float(similarities[i])
            })
        
        return results


def main():
    """测试主函数"""
    import os
    if not os.path.exists('merged_cases_with_focus.json'):
        print("❌ 找不到 merged_cases_with_focus.json，请先运行 generate_dispute_focus.py")
        return

    matcher = LegalCaseMatcher('merged_cases_with_focus.json')
    
    print("请输入您要查询的法律案例描述:")
    query = input().strip()
    
    if not query:
        query = "公司卖杯子被诉外观设计侵权"
        print(f"\n使用默认查询: {query}")

    top_cases = matcher.find_top_k_similar_cases(query, k=5)
    
    print(f"\n最相似的5个案例 (基于争议焦点):")
    for i, result in enumerate(top_cases):
        case = result['case']
        similarity = result['similarity']
        print(f"\n--- 案例 {i+1} (相似度: {similarity:.4f}) ---")
        
        instruction = case.get('instruction', 'N/A')
        print(f"📌 指令: {instruction}")
        
        input_data = case.get('input', {})
        if '法人' in input_data:
            lines = input_data['法人'].split('\n')[:2]
            print(f"👨‍⚖️ 法人: {' | '.join(lines)}")
        if '争议焦点' in input_data:
            print(f"🎯 争议焦点: {input_data['争议焦点']}")


if __name__ == "__main__":
    main()
