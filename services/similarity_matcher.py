# similarity_matcher.py
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np
import os

class CauseSimilarityMatcher:
    def __init__(self, cases_with_causes):
        self.cases = cases_with_causes
        self.causes = [item["cause"] for item in cases_with_causes]
        self.ids = [item["id"] for item in cases_with_causes]

        local_model_path = "./models/sbert-multilingual"
        if not os.path.exists(local_model_path):
            raise FileNotFoundError(f"模型路径不存在: {local_model_path}")

        print(f"🔄 加载本地多语言句向量模型: {local_model_path}")
        try:
            self.model = SentenceTransformer(local_model_path)
            # 尝试显式设置设备
            device = "cuda" if torch.cuda.is_available() else "cpu"
            self.model.to(device)
        except Exception as e:
            print(f"模型加载失败: {e}")
            # 降级方案：使用更简单的模型
        try:
            self.model = SentenceTransformer('paraphrase-MiniLM-L6-v2')
            device = "cuda" if torch.cuda.is_available() else "cpu"
            self.model.to(device)
        except Exception as e2:
            print(f"降级模型也加载失败: {e2}")
            self.model = None
            self.model = SentenceTransformer(local_model_path)
            print("✅ 模型加载完成")

        print("📊 正在编码所有‘纠纷原因’...")
        # self.embeddings = self.model.encode(self.causes, convert_to_tensor=False)
        print("✅ 编码完成")

    def find_similar(self, query: str, threshold=0.05) -> list:
        """
        查找与 query 相似度 > threshold 的案例
        """
        query_vec = self.model.encode([query], convert_to_numpy=True)
        sims = cosine_similarity(query_vec, self.embeddings)[0]

        results = [
            {"id": self.ids[i], "cause": self.causes[i], "similarity": float(sims[i])}
            for i, sim in enumerate(sims) if sim >= threshold
        ]
        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results


