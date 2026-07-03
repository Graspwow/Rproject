import json

from abc import ABC

class ModelBase(ABC):

    def to_dict(self):
        return self.__dict__

class UserModel(ModelBase):
    def __init__(self, kwargs: dict):
        self.id = kwargs.get('id')
        self.tenant_id = kwargs.get('tenant_id')
        self.llm_factory = kwargs.get('llm_factory')
        self.model_type = kwargs.get('model_type')
        self.llm_name = kwargs.get('llm_id')
        self.api_key = kwargs.get('api_key')
        self.api_base = kwargs.get('api_base')
        self.max_tokens = kwargs.get('max_tokens')


class KnowledgeMode(ModelBase):
    def __init__(self, kwargs: dict):
        self.id = kwargs.get('id')
        self.embd_id = kwargs.get('embd_id')
        self.parser_id = kwargs.get('parser_id')
        self.es_index = kwargs.get('es_index')

class DialogMode(ModelBase):
    DEFAULT_LANGUAGE = 'Chinese'

    def __init__(self, kwargs: dict):
        # 获取所有需要的值
        id_ = kwargs.get('id')
        llm_id = kwargs.get('llm_id')
        llm_type = kwargs.get('llm_type')
        prompt_config = kwargs.get('prompt_config')
        rerank_id = kwargs.get('rerank_id')
        top_n = kwargs.get('top_n')
        top_k = kwargs.get('top_k')
        language = kwargs.get('language', self.DEFAULT_LANGUAGE)
        similarity_threshold = float(kwargs.get('similarity_threshold') or 0.7)
        vector_similarity_weight = float(kwargs.get('vector_similarity_weight') or 0.7)
        llm_setting = kwargs.get('llm_setting')
        do_refer = kwargs.get('do_refer')
        self.kb_ids = kwargs.get('kb_ids')

        # 初始化属性
        self.id = id_
        self.llm_id = llm_id
        self.llm_type = llm_type
        self.prompt_config = self._parse_json(prompt_config)
        self.rerank_id = rerank_id
        self.top_n = top_n
        self.top_k = top_k
        self.language = language
        self.similarity_threshold = similarity_threshold
        self.vector_similarity_weight = vector_similarity_weight
        self.llm_setting = self._parse_json(llm_setting)
        self.do_refer = do_refer

    def _parse_json(self, value):
        try:
            if isinstance(value, str):
                return json.loads(value)
            return value
        except (TypeError, json.JSONDecodeError):
            return None


class MessageModel(ModelBase):
    def __init__(self, kwargs: dict):
        self.message_id = kwargs.get('message_id')
        self.role = kwargs.get('role')
        self.content = kwargs.get('content')


class DocumentModel(ModelBase):
    def __init__(self, kwargs: dict):
        self.doc_id = kwargs.get('doc_id')
        self.file_path = kwargs.get('file_path')
        self.file_type = kwargs.get('file_type')


class ConversationModel(ModelBase):
    def __init__(self, kwargs: dict):
        self.conversation_id = kwargs.get('conversation_id')
        self.docs = [DocumentModel(m) for m in kwargs.get('docs')] if kwargs.get('docs') and len(kwargs.get('docs')) > 0 else []
        self.messages = [MessageModel(m) for m in kwargs.get('messages')] if kwargs.get('messages') and len(kwargs.get('messages')) > 0 else []
        self.dialog = DialogMode(kwargs.get('dialog')) if kwargs.get('dialog') else None
        self.knowledge = [KnowledgeMode(m) for m in kwargs.get('knowledgebase')] if kwargs.get('knowledgebase') else []
        self.user_models = [UserModel(m) for m in kwargs.get('user_model')] if kwargs.get('user_model') and len(kwargs.get('user_model')) > 0 else []
        self.reference = []


    def add_message(self, context, message_id, role):
        """
        参数:
            context: 消息内容
            message_id: 消息id
            role:  角色

        返回:
        """
        self.messages.append(MessageModel({"role": role, "content": context, "id": message_id}))

    def add_reference(self, chunks: list, doc_aggs: list):
        """
        参数:
            chunks: 引用文本片段
            doc_aggs: 引用文本id
        """
        self.reference.append({"chunks": chunks, "doc_aggs": doc_aggs})

