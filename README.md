# 通义千问-Turbo 模型调用程序

这个程序可以调用通义千问-Turbo大模型，发送消息并接收回复。

## 使用方法

1. 安装依赖:
   ```
   pip install -r requirements.txt
   ```

2. 运行程序:
   ```
   python qwen_chat.py
   ```

3. 根据提示输入你想发送给大模型的消息，程序会打印出大模型的回复。

文件说明：

项目中的三个Python文件各自的功能如下：

1. `qwen_chat.py`：这个文件主要负责与阿里云百炼平台的Qwen大模型进行交互。它包含以下主要功能：
   - `call_qwen_model`函数：调用Qwen大模型API，发送提示并获取响应。
   - `extract_legal_elements`函数：使用大模型从法律案例文本中提取核心法律要素，如原告、被告、客体等。
   - `main`函数：提供一个交互式界面，允许用户输入法律案例文本，然后调用`extract_legal_elements`函数提取要素，并使用`LegalCaseMatcher`找到相似案例。

2. `legal_case_matcher.py`：这个文件实现了法律案例匹配功能。它包含以下主要组件：
   - `LegalCaseMatcher`类：负责加载法律案例数据，准备文本，向量化文本，并根据查询文本找到最相似的案例。
     - `_load_cases`方法：从JSON文件加载案例数据。
     - `_prepare_texts`方法：准备用于计算相似度的文本。
     - `_vectorize_texts`方法：使用TF-IDF向量化文本数据。
     - `find_top_k_similar_cases`方法：根据余弦相似度找到最相似的K个案例。
   - `main`函数：提供一个简单的交互式界面，允许用户输入查询文本，并显示最相似的案例。

3. `app.py`：这个文件是Flask Web应用的主文件，它将法律案例要素提取和匹配功能通过Web界面提供给用户。它包含以下主要部分：
   - Flask应用初始化和路由设置。
   - `index`路由：渲染前端页面`index.html`。
   - `analyze_case` API路由：接收前端发送的案例文本，调用`qwen_chat.py`中的`extract_legal_elements`函数提取法律要素，然后使用`legal_case_matcher.py`中的`LegalCaseMatcher`找到相似案例，并将结果以JSON格式返回给前端。
   - 应用启动配置：设置应用在0.0.0.0:5000上运行，并启用调试模式。
        