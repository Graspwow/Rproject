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
import re
import json
from api.db.services.conversation_service import structure_answer
from functools import partial
import pandas as pd
from api.db import LLMType
from api.db.services.dialog_service import message_fit_in
from api.db.services.llm_service import LLMBundle
from api import settings
from agent.component.base import ComponentBase, ComponentParamBase


class GenerateParam(ComponentParamBase):
    """
    Define the Generate component parameters.
    """

    def __init__(self):
        super().__init__()
        self.llm_id = ""
        self.prompt = ""
        self.max_tokens = 0
        self.temperature = 0
        self.top_p = 0
        self.presence_penalty = 0
        self.frequency_penalty = 0
        self.cite = True
        self.parameters = []

    def check(self):
        self.check_decimal_float(self.temperature, "[Generate] Temperature")
        self.check_decimal_float(self.presence_penalty, "[Generate] Presence penalty")
        self.check_decimal_float(self.frequency_penalty, "[Generate] Frequency penalty")
        self.check_nonnegative_number(self.max_tokens, "[Generate] Max tokens")
        self.check_decimal_float(self.top_p, "[Generate] Top P")
        self.check_empty(self.llm_id, "[Generate] LLM")
        # self.check_defined_type(self.parameters, "Parameters", ["list"])

    def gen_conf(self):
        conf = {}
        if self.max_tokens > 0:
            conf["max_tokens"] = self.max_tokens
        if self.temperature > 0:
            conf["temperature"] = self.temperature
        if self.top_p > 0:
            conf["top_p"] = self.top_p
        if self.presence_penalty > 0:
            conf["presence_penalty"] = self.presence_penalty
        if self.frequency_penalty > 0:
            conf["frequency_penalty"] = self.frequency_penalty
        return conf


class Generate(ComponentBase):
    component_name = "Generate"

    def get_dependent_components(self):
        """
        获取所有依赖的组件ID列表。

        本方法通过遍历参数集合来收集每个参数所关联的组件ID。
        这些组件ID代表了当前对象所依赖的所有组件。

        Returns:
            list: 包含所有依赖组件ID的列表。
        """
        # 使用列表推导式从参数字典中提取组件ID
        if self._param.parameters:
            cpnts = set([para["component_id"].split("@")[0] for para in self._param.parameters \
                         if para.get("component_id") \
                         and para["component_id"].lower().find("answer") < 0 \
                         and para["component_id"].lower().find("begin") < 0])
        else:
            inputs = self.get_input_elements()
            cpnts = set([i["key"] for i in inputs[1:] if i["key"].lower().find("answer") < 0 and i["key"].lower().find("begin") < 0])

        # 返回收集到的组件ID列表
        return list(cpnts)

    def set_cite(self, retrieval_res, answer):
        """
        为回答设置引用信息。

        该函数首先对检索结果进行预处理，包括去除空值和填充空的响应字段。然后，它使用LLMBundle进行引文插入，
        并根据插入结果整理文档集合。最后，它构建一个包含回答和引用信息的字典返回。

        参数:
        - retrieval_res: DataFrame, 包含检索结果的数据框，应至少包含"vector"和"content_ltks"列。
        - answer: str, 初始回答字符串。

        返回:
        - dict, 包含处理后的回答和引用信息的字典。
        """

        # 如果存在"empty_response"列，用空字符串填充空值
        if "empty_response" in retrieval_res.columns:
            retrieval_res["empty_response"].fillna("", inplace=True)
        chunks = json.loads(retrieval_res["chunks"][0])
        # 使用LLMBundle插入引文，获取处理后的回答和引用索引
        answer, idx = settings.retrievaler.insert_citations(answer, [ck["content_ltks"] for ck in chunks],
                                                   [ck["vector"] for ck in chunks],
                                                   LLMBundle(self._canvas.get_tenant_id(), LLMType.EMBEDDING,
                                                             self._canvas.get_embedding_model()
                                                             ), tkweight=0.7,
                                                   vtweight=0.3)

        # 初始化文档ID集合和召回文档列表，用于后续去重
        doc_ids = set([])
        recall_docs = []

        # 遍历引用索引，整理召回的文档信息
        for i in idx:
            did = chunks[int(i)]["doc_id"]
            if did in doc_ids:
                continue
            doc_ids.add(did)
            recall_docs.append({"doc_id": did, "doc_name": chunks[int(i)]["docnm_kwd"]})

        # 构建引用信息字典，包括文档片段和文档集合
        reference = {
            "chunks": chunks,
            "doc_aggs": recall_docs
        }

        # 如果回答中包含无效键或API提示，附加相应的提醒信息
        if answer.lower().find("invalid key") >= 0 or answer.lower().find("invalid api") >= 0:
            answer += "请设置LLM API-Key!"

        # 构建最终返回的字典，包含处理后的回答和引用信息
        res = {"content": answer, "reference": reference}
        res = structure_answer(None, res, "", "")

        return res

    def get_input_elements(self):
        key_set = set([])
        res = [{"key": "user", "name": "Input your question here:"}]
        if self._param.parameters:
            return [{"key": "user", "name": "Input your question here:"}, *self._param.parameters]
        else:
            for r in re.finditer(r"\{([a-z]+[:@][a-z0-9_-]+)\}", self._param.prompt, flags=re.IGNORECASE):
                cpn_id = r.group(1)
                if cpn_id in key_set:
                    continue
                if cpn_id.lower().find("begin@") == 0:
                    cpn_id, key = cpn_id.split("@")
                    for p in self._canvas.get_component(cpn_id)["obj"]._param.query:
                        if p["key"] != key:
                            continue
                        res.append({"key": r.group(1), "name": p["name"]})
                        key_set.add(r.group(1))
                    continue
                cpn_nm = self._canvas.get_component_name(cpn_id)
                if not cpn_nm:
                    continue
                res.append({"key": cpn_id, "name": cpn_nm})
                key_set.add(cpn_id)

            return res

    def _run(self, history, **kwargs):
        """
        执行聊天处理的核心函数。

        参数:
            history: 聊天历史记录。
            **kwargs: 动态参数，用于传递给聊天模型或处理过程中间结果。

        返回:
            根据不同的聊天处理结果，返回不同的数据结构。
        """
        # 初始化聊天模型
        chat_mdl = LLMBundle(self._canvas.get_tenant_id(), LLMType.CHAT, self._param.llm_id)
        # 获取聊天提示模板
        prompt = self._param.prompt

        retrieval_res = []
        self._param.inputs = []
        # 兼容两种方式
        if self._param.parameters:
            # 根据参数配置，获取组件输出并更新kwargs
            for para in self._param.parameters:
                if not para.get("component_id"): continue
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
                        assert False, f"Can't find parameter '{key}' for {cpn_id}"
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
                    if cpn.component_name.lower() == "retrieval":
                        retrieval_res.append(out)
                    kwargs[para["key"]] = "  - " + "\n - ".join(
                        [o if isinstance(o, str) else str(o) for o in out["content"]])
                self._param.inputs.append({"component_id": para["component_id"], "content": kwargs[para["key"]]})
        else:
            for para in self.get_input_elements()[1:]:
                if para["key"].lower().find("begin@") == 0:
                    cpn_id, key = para["key"].split("@")
                    for p in self._canvas.get_component(cpn_id)["obj"]._param.query:
                        if p["key"] == key:
                            kwargs[para["key"]] = p.get("value", "")
                            self._param.inputs.append(
                                {"component_id": para["key"], "content": kwargs[para["key"]]})
                            break
                    else:
                        assert False, f"Can't find parameter '{key}' for {cpn_id}"
                    continue

                component_id = para["key"]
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
                    if cpn.component_name.lower() == "retrieval":
                        retrieval_res.append(out)
                    kwargs[para["key"]] = "  - " + "\n - ".join([o if isinstance(o, str) else str(o) for o in out["content"]])
                self._param.inputs.append({"component_id": para["key"], "content": kwargs[para["key"]]})

        if retrieval_res:
            retrieval_res = pd.concat(retrieval_res, ignore_index=True)
        else:
            retrieval_res = pd.DataFrame([])

        # 更新prompt中的变量
        for n, v in kwargs.items():
            prompt = re.sub(r"\{%s\}" % re.escape(n), re.escape(str(v)), prompt)

        if not self._param.inputs and prompt.find("{input}") >= 0:
            retrieval_res = self.get_input()
            input = ("  - " + "\n  - ".join(
                [c for c in retrieval_res["content"] if isinstance(c, str)])) if "content" in retrieval_res else ""
            prompt = re.sub(r"\{input\}", re.escape(input), prompt)

        # 获取下游组件，根据条件判断是否启用流式输出
        downstreams = self._canvas.get_component(self._id)["downstream"]
        if kwargs.get("stream") and len(downstreams) == 1 and self._canvas.get_component(downstreams[0])[
            "obj"].component_name.lower() == "answer":
            return partial(self.stream_output, chat_mdl, prompt, retrieval_res, user_id=kwargs.get("user_id", None))

        # 处理空应答情况
        if "empty_response" in retrieval_res.columns and not "".join(retrieval_res["content"]):
            res = {"content": "\n- ".join(retrieval_res["empty_response"]) if "\n- ".join(
                retrieval_res["empty_response"]) else "在知识库中找不到任何内容!", "reference": []}
            return pd.DataFrame([res])

        # 准备聊天上下文并进行聊天
        msg = self._canvas.get_history(self._param.message_history_window_size)
        if len(msg) < 1:
            msg.append({"role": "user", "content": " "})
        _, msg = message_fit_in([{"role": "system", "content": prompt}, *msg], int(chat_mdl.max_length * 0.97))
        if len(msg) < 2:
            msg.append({"role": "user", "content": " "})
        gen_conf = self._param.gen_conf()
        if "user_id" in kwargs:
            gen_conf["user_id"] = kwargs["user_id"]
        ans = chat_mdl.chat(msg[0]["content"], msg[1:], gen_conf)
        ans = re.sub(r"^.*</think>", "", ans, flags=re.DOTALL)

        if self._param.cite and "chunks" in retrieval_res.columns:
            res = self.set_cite(retrieval_res, ans)
            return pd.DataFrame([res])

        return Generate.be_output(ans)

    def stream_output(self, chat_mdl, prompt, retrieval_res, user_id):
        res = None
        if "empty_response" in retrieval_res.columns and not "".join(retrieval_res["content"]):
            empty_res = "\n- ".join([str(t) for t in retrieval_res["empty_response"] if str(t)])
            res = {"content": empty_res if empty_res else "在知识库中找不到任何内容!", "reference": []}
            yield res
            self.set_output(res)
            return

        msg = self._canvas.get_history(self._param.message_history_window_size)
        if len(msg) < 1: msg.append({"role": "user", "content": " "})
        _, msg = message_fit_in([{"role": "system", "content": prompt}, *msg], int(chat_mdl.max_length * 0.97))
        if len(msg) < 2: msg.append({"role": "user", "content": " "})
        answer = ""
        gen_conf = self._param.gen_conf()
        gen_conf["user_id"] = user_id
        for ans in chat_mdl.chat_streamly(msg[0]["content"], msg[1:], gen_conf):
            res = {"content": ans, "reference": []}
            answer = ans
            yield res

        if self._param.cite and "chunks" in retrieval_res.columns:
            res = self.set_cite(retrieval_res, answer)
            yield res

        self.set_output(res)

    def debug(self, **kwargs):
        chat_mdl = LLMBundle(self._canvas.get_tenant_id(), LLMType.CHAT, self._param.llm_id)
        prompt = self._param.prompt

        for para in self._param.debug_inputs:
            kwargs[para["key"]] = para.get("value", "")

        for n, v in kwargs.items():
            prompt = re.sub(r"\{%s\}" % re.escape(n), str(v).replace("\\", " "), prompt)

        u = kwargs.get("user")
        ans = chat_mdl.chat(prompt, [{"role": "user", "content": u if u else "Output: "}], self._param.gen_conf())
        return pd.DataFrame([ans])
