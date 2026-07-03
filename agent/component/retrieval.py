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
import logging
from abc import ABC

import pandas as pd
import re
import json

from api.db import LLMType
from api.db.services.llm_service import LLMBundle
from api import settings
from rag.prompts import kb_prompt
from agent.component.base import ComponentBase, ComponentParamBase
from rag.svr import requests_server
from rag.utils.tavily_conn import Tavily
from api.utils import get_base_config

model_config = get_base_config("llm_model", {})
model=model_config.get("default_model", 'Qwen2.5-32B-Instruct-GPTQ-Int8')


class RetrievalParam(ComponentParamBase):

    """
    Define the Retrieval component parameters.
    """
    def __init__(self):
        super().__init__()
        self.similarity_threshold = 0.2
        self.keywords_similarity_weight = 0.5
        self.top_n = 8
        self.top_k = 1024
        self.kb_ids = []
        self.doc_ids = []
        self.rerank_id = ""
        self.empty_response = ""
        self.tavily_api_key = ""
        self.parameters = None
        self.use_kg = False

    def check(self):
        self.check_decimal_float(self.similarity_threshold, "[Retrieval] Similarity threshold")
        self.check_decimal_float(self.keywords_similarity_weight, "[Retrieval] Keywords similarity weight")
        self.check_positive_number(self.top_n, "[Retrieval] Top N")

    def gen_conf(self, data: dict = None):
        conf = {}
        if data is None:
            if self.height > 0: conf["kb_ids"] = self.kb_ids
        else:
            conf["kb_ids"] = data["kb_ids"] if "kb_ids" in data and data["kb_ids"] != "" else []
            self.kb_ids = conf["kb_ids"]
        return conf


class Retrieval(ComponentBase, ABC):
    component_name = "Retrieval"

    def _run(self, history, **kwargs):
        query = self.get_input()
        query = str(query["content"][0]) if "content" in query else ""
        query = re.split(r"(USER:|ASSISTANT:)", query)[-1]

        ## TODO 设置传入进来的变量
        param = str(self._param)
        self._param.inputs = []
        if self._param.parameters is not None:
            for para in self._param.parameters:
                if not para.get("component_id"):
                    continue
                component_id = para["component_id"].split("@")[0]
                if para["component_id"].lower().find("@") >= 0:
                    cpn_id, key = para["component_id"].split("@")
                    for p in self._canvas.get_component(cpn_id)["obj"]._param.query:
                        if p["key"] == key:
                            kwargs[para["key"]] = p.get("value", "")
                            self._param.inputs.append(
                                {"component_id": para["component_id"], "content": kwargs[para["key"]]})
                            break
                    else:
                        assert False, f"找不到{cpn_id}的参数{key}"
                    continue

                cpn = self._canvas.get_component(component_id)["obj"]
                if cpn.component_name.lower() == "answer":
                    hist = self._canvas.get_history(1)
                    if hist:
                        hist = hist[0]["content"]
                    else:
                        hist = ""
                    kwargs[para["key"]] = hist
                    continue
                _, out = cpn.output(allow_partial=False)
                if "content" not in out.columns:
                    kwargs[para["key"]] = ""
                else:
                    # if cpn.component_name.lower() == "retrieval":
                    #     retrieval_res.append(out)
                    kwargs[para["key"]] = "  - " + "\n - ".join(
                        [o if isinstance(o, str) else str(o) for o in out["content"]])
                self._param.inputs.append({"component_id": para["component_id"], "content": kwargs[para["key"]]})

            for n, v in kwargs.items():
                param = re.sub(r"\{%s\}" % re.escape(n), str(v).replace("\\", " "), param)

            param_dict = json.loads(param)
            gen_conf = self._param.gen_conf(param_dict)

        # 获取知识库
        kbs = requests_server.get_knowledge_by_ids(self._param.kb_ids)
        if not kbs:
            return Retrieval.be_output("")

        embd_nms = list(set([kb["embd_id"] for kb in kbs]))
        assert len(embd_nms) == 1, "知识库使用不同的嵌入模型."

        embd_mdl = LLMBundle(self._canvas.get_tenant_id(), LLMType.EMBEDDING, embd_nms[0])
        self._canvas.set_embedding_model(embd_nms[0])

        rerank_mdl = None
        if self._param.rerank_id:
            rerank_mdl = LLMBundle(self._canvas.get_tenant_id(), LLMType.RERANK, self._param.rerank_id)

        if kbs:
            kbinfos = settings.retrievaler.retrieval(query, embd_mdl, self._param.kb_ids, self._param.kb_ids,
                                        1, self._param.top_n, self._param.similarity_threshold, 1 - self._param.keywords_similarity_weight,
                                        aggs=False, rerank_mdl=rerank_mdl, doc_ids=self._param.doc_ids)
        else:
            kbinfos = {"chunks": [], "doc_aggs": []}

        print(f"=====================================知识库数据 start===========================================")
        print(f"{kbinfos}")
        print(f"=====================================知识库数据 end===========================================")

        if self._param.use_kg and kbs:
            ck = settings.kg_retrievaler.retrieval(query,
                                                   [self._canvas.get_tenant_id()],
                                                   self._param.kb_ids,
                                                   embd_mdl,
                                                   LLMBundle(self._canvas.get_tenant_id(), LLMType.CHAT, model))
            if ck["content_with_weight"]:
                kbinfos["chunks"].insert(0, ck)

        if self._param.tavily_api_key:
            tav = Tavily(self._param.tavily_api_key)
            tav_res = tav.retrieve_chunks(query)
            kbinfos["chunks"].extend(tav_res["chunks"])
            kbinfos["doc_aggs"].extend(tav_res["doc_aggs"])

        if not kbinfos["chunks"]:
            df = Retrieval.be_output("")
            if self._param.empty_response and self._param.empty_response.strip():
                df["empty_response"] = self._param.empty_response
            return df

        df = pd.DataFrame({"content": kb_prompt(kbinfos, 200000), "chunks": json.dumps(kbinfos["chunks"])})
        logging.debug("{} {}".format(query, df))
        return df.dropna()