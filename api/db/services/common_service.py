import json

class Dialog:
    def __init__(self, request):
        """
        "llm_id": "", // 模型id 格式 模型名称@模型工厂
        "prompt_config": {
          "empty_response": "", // 查询为空时响应
          "keyword": "", //关键词添加
        }, //提示词配置
        "rerank_id": "", //重排模型id
        "top_n": 2, //一次返回多少条数据
        "top_k": 2, //前几个最相关数据
        "language": "" //使用语言，不传默认中文
        "kb_ids": [], // 知识库ids(可选)
        "similarity_threshold": 0.8,	// 相识度阈值
        "vector_similarity_weight": 0.8, //向量相似度权重
        "llm_setting": {}, 对话的模型设置
        """

        self.id = request.get("id", None)
        self.tenant_id = request.get("tenant_id", None)
        self.name = request.get("name", None)
        self.description = request.get("description", None)
        self.icon = request.get("icon", None)
        # 模型id
        self.llm_id = request.get("llm_id")
        # llm配置
        self.llm_setting = request.get("llm_setting")
        # 语言
        self.language = request.get("language", "Chinese")
        # llm类型
        self.llm_type = request.get("llm_type")
        # 提示词类型
        self.prompt_type = request.get("prompt_type")
        # 提示词配置
        self.prompt_config = json.load(request.get("prompt_config")) if request.get("prompt_config") else None
        # 搜索相似度阈值
        self.similarity_threshold = request.get("similarity_threshold")
        # 向量相似度权重
        self.vector_similarity_weight = request.get("vector_similarity_weight")
        self.top_n = request.get("top_n")
        self.top_k = request.get("top_k", 1024)
        # 是否在答案中插入参考索引
        self.do_refer = request.get("do_refer", False)
        # 重排模型id
        self.rerank_id = request.get("rerank_id")
        # 知识库ids
        self.kb_ids = request.get("kb_ids")
        self.llm_setting = json.loads(request.get("llm_setting")) if request.get("llm_setting") else None


class knowledgebase:
    def __init__(self, request):
        """
        "embd_id": "", // 嵌入模型名称,
        "parser_id": "", // 解析类型
        "es_index": "", // es中的索引名称, 目前ragflow是使用tenant_id
        """
        self.embd_id = request.get("embd_id")
        self.parser_id = request.get("parser_id")
        self.es_index = request.get("es_index")

