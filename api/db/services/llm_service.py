#
#  Copyright 2024 The InfiniFlow Authors. All Rights Reserved.
#
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
#
import os.path
from typing import List, Dict, TypedDict

from api.entity.model_entity import UserModel
from rag.llm import EmbeddingModel, CvModel, ChatModel, RerankModel, Seq2txtModel, TTSModel
from api.db import LLMType
from rag.svr import requests_server
import json

class LLMService:

    models: Dict[str, List[UserModel]] = {}

    @classmethod
    def model_instance(cls, tenant_id, llm_name, llm_type, lang="Chinese"):

        model_config = cls.query_model(tenant_id, llm_name, llm_type)

        if not model_config:
            raise Exception("模型引用不到任何模型，请检查配置文件")

        if llm_type == LLMType.EMBEDDING.value:
            if model_config.llm_factory not in EmbeddingModel:
                return
            return EmbeddingModel[model_config.llm_factory](
                model_config.api_key, model_config.llm_name, base_url=model_config.api_base)

        if llm_type == LLMType.RERANK:
            if model_config.llm_factory not in RerankModel:
                return
            return RerankModel[model_config.llm_factory](
                model_config.api_key, model_config.llm_name, base_url=model_config.api_base)

        if llm_type == LLMType.IMAGE2TEXT.value:
            if model_config.llm_factory not in CvModel:
                return
            return CvModel[model_config.llm_factory](
                model_config.api_key, model_config.llm_name, lang,
                base_url=model_config.api_base
            )

        if llm_type == LLMType.CHAT.value:
            if model_config.llm_factory not in ChatModel:
                return
            return ChatModel[model_config.llm_factory](
                model_config.api_key, model_config.llm_name, base_url=model_config.api_base)

        if llm_type == LLMType.SPEECH2TEXT:
            if model_config.llm_factory not in Seq2txtModel:
                return
            return Seq2txtModel[model_config.llm_factory](
                key=model_config.api_key, model_name=model_config.llm_name,
                lang=lang,
                base_url=model_config.api_base
            )
        if llm_type == LLMType.TTS:
            if model_config.llm_factory not in TTSModel:
                return
            return TTSModel[model_config.llm_factory](
                model_config.api_key,
                model_config.llm_name,
                base_url=model_config.api_base,
            )

        if llm_type == LLMType.IMAGE2IMAGE:
            if model_config.llm_factory not in CvModel:
                return
            return CvModel[model_config.llm_factory](
                model_config.api_key,
                model_config.llm_name,
                base_url=model_config.api_base
            )


    @classmethod
    def query_model(cls, tenant_id, llm_name, llm_type):
        if bool(cls.models) or cls.models.get(tenant_id) is None:
            cls.pull_models(tenant_id)
        models = cls.models.get(tenant_id)
        if models is None:
            return None
        llm = [model for model in models if
                        (model.id == llm_name or model.llm_name == llm_name) and llm_type in model.model_type.split(',')]
        return llm[0] if llm else None

    @classmethod
    def pull_models(cls, tenant_id):
        models = requests_server.get_model_by_id(tenant_id)
            # models = [
            #     {
            #         "llm_id": "qwen25_0_5b",
            #         "model_type": "chat",
            #         "api_key": "",
            #         "api_base": "http://135.31.64.140:7286",
            #         "used_tokens": 1024,
            #         "llm_factory": "LocalAI"
            #     },
            #     {
            #         "llm_id": "BAAI/bge-large-zh-v1.5",
            #         "model_type": "embedding",
            #         "used_tokens": 1024,
            #         "llm_factory": "BAAI"
            #     }
            # ]
        user_model = [UserModel(m) for m in models] if models is not None and len(models) > 0 else []
        cls.models[tenant_id] = user_model if len(user_model) > 0 else None




class LLMBundle(object):
    def __init__(self, tenant_id, llm_type, llm_name, lang="Chinese"):
        self.tenant_id = tenant_id
        self.llm_type = llm_type
        self.llm_name = llm_name
        self.mdl = LLMService.model_instance(self.tenant_id, self.llm_name, self.llm_type, lang=lang)
        assert self.mdl, "Can't find model for {}/{}".format(
            llm_type, llm_name)

        if not hasattr(self.mdl, 'max_token') or self.mdl.max_tokens is None or self.mdl.max_tokens == 0:
            self.max_length = 128000
        else:
            self.max_length = self.mdl.max_tokens


    def encode(self, texts: list, batch_size=32):
        emd, used_tokens = self.mdl.encode(texts)
        # if not TenantLLMService.increase_usage(
        #         self.tenant_id, self.llm_type, used_tokens):
        #     database_logger.error(
        #         "Can't update token usage for {}/EMBEDDING used_tokens: {}".format(self.tenant_id, used_tokens))
        return emd, used_tokens

    def encode_queries(self, query: str):
        emd, used_tokens = self.mdl.encode_queries(query)
        # if not TenantLLMService.increase_usage(
        #         self.tenant_id, self.llm_type, used_tokens):
        #     database_logger.error(
        #         "Can't update token usage for {}/EMBEDDING used_tokens: {}".format(self.tenant_id, used_tokens))
        return emd, used_tokens

    def similarity(self, query: str, texts: list):
        sim, used_tokens = self.mdl.similarity(query, texts)
        # if not TenantLLMService.increase_usage(
        #         self.tenant_id, self.llm_type, used_tokens):
        #     database_logger.error(
        #         "Can't update token usage for {}/RERANK used_tokens: {}".format(self.tenant_id, used_tokens))
        return sim, used_tokens

    def describe(self, image, max_tokens=300):
        txt, used_tokens = self.mdl.describe(image, max_tokens)
        # if not TenantLLMService.increase_usage(
        #         self.tenant_id, self.llm_type, used_tokens):
        #     database_logger.error(
        #         "Can't update token usage for {}/IMAGE2TEXT used_tokens: {}".format(self.tenant_id, used_tokens))
        return txt

    def transcription(self, audio):
        txt, used_tokens = self.mdl.transcription(audio)
        # if not TenantLLMService.increase_usage(
        #         self.tenant_id, self.llm_type, used_tokens):
        #     database_logger.error(
        #         "Can't update token usage for {}/SEQUENCE2TXT used_tokens: {}".format(self.tenant_id, used_tokens))
        return txt

    def tts(self, text):
        for chunk in self.mdl.tts(text):
            if isinstance(chunk,int):
            #     if not TenantLLMService.increase_usage(
            #         self.tenant_id, self.llm_type, chunk, self.llm_name):
            #             database_logger.error(
            #                 "Can't update token usage for {}/TTS".format(self.tenant_id))
                return
            yield chunk

    def chat(self, system, history, gen_conf):
        txt, used_tokens = self.mdl.chat(system, history, gen_conf)
        # if isinstance(txt, int) and not TenantLLMService.increase_usage(
        #         self.tenant_id, self.llm_type, used_tokens, self.llm_name):
        #     database_logger.error(
        #         "Can't update token usage for {}/CHAT llm_name: {}, used_tokens: {}".format(self.tenant_id, self.llm_name, used_tokens))
        print("used_tokens: ", used_tokens)
        return txt

    def chat_streamly(self, system, history, gen_conf):
        for txt in self.mdl.chat_streamly(system, history, gen_conf):
            if isinstance(txt, int):
                return
            yield str(txt)

    def transform(self, system, gen_conf, history, image=""):
        txt, used_tokens = self.mdl.chat(system, gen_conf, history, image)
        return txt

