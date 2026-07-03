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

import binascii
import json
import logging
import os
import json
import re
import datetime
from collections import defaultdict
from copy import deepcopy
from timeit import default_timer as timer

from api import settings
from api.db import LLMType, ParserType, StatusEnum
from api.db.services.llm_service import LLMService, LLMBundle
from api.utils.file_utils import get_project_base_directory
from rag.app.resume import forbidden_select_fields4resume
from rag.nlp.search import index_name
from rag.svr import requests_server
from rag.utils import rmSpace, num_tokens_from_string, encoder
from api.utils.file_utils import get_project_base_directory
from rag.svr import requests_server


def message_fit_in(msg, max_length=4000):
    """
    将给定的消息调整到指定的最大长度内。

    :param msg: 消息列表，每个消息包含'role'和'content'字段。
    :param max_length: 最大允许的令牌长度。
    :return: 消息的总令牌长度和调整后的消息列表。
    """

    # 定义一个内部函数来计算消息列表的总令牌长度
    def count():
        nonlocal msg
        tks_cnts = []
        for m in msg:
            tks_cnts.append(
                {"role": m["role"], "count": num_tokens_from_string(m["content"])})
            print("token count: ", m, num_tokens_from_string(m["content"]))
        total = 0
        for m in tks_cnts:
            total += m["count"]
        return total

    # 计算初始消息列表的总令牌长度
    c = count()
    # 如果总长度未超过最大长度，则直接返回
    if c < max_length:
        return c, msg

    # 移除除最后一个消息外的所有非系统消息，以减少令牌长度
    msg_ = [m for m in msg[:-1] if m["role"] == "system"]
    msg_.append(msg[-1])
    msg = msg_
    c = count()
    # 再次检查总长度是否在最大长度内
    if c < max_length:
        return c, msg

    # 计算第一个和最后一个系统消息的令牌长度
    ll = num_tokens_from_string(msg_[0]["content"])
    l = num_tokens_from_string(msg_[-1]["content"])
    # 根据令牌长度的比例决定是否截断第一个系统消息
    if ll / (ll + l) > 0.8:
        m = msg_[0]["content"]
        m = encoder.decode(encoder.encode(m)[:max_length - l])
        msg[0]["content"] = m
        return max_length, msg

    # 如果不满足上述条件，则截断第二个系统消息
    m = msg_[1]["content"]
    m = encoder.decode(encoder.encode(m)[:max_length - l])
    msg[1]["content"] = m
    return max_length, msg


def llm_id2llm_type(llm_id):
    # llm_id = llm_id.split("@")[0]
    fnm = os.path.join(get_project_base_directory(), "conf")
    llm_factories = json.load(open(os.path.join(fnm, "llm_factories.json"), "r"))
    for llm_factory in llm_factories["factory_llm_infos"]:
        for llm in llm_factory["llm"]:
            if llm_id == llm["llm_name"]:
                return llm["model_type"].strip(",")[-1]


def chat(dialog, messages, stream=True, **kwargs):
    # 确保最后一条消息来自用户
    assert messages[-1]["role"] == "user", "此对话的最后一个内容不是来自用户。"

    st = timer()

    # 查询 LLM 服务
    llm = LLMService.query_model(tenant_id=kwargs["tenant_id"], llm_name=dialog.llm_id, llm_type=dialog.llm_type)
    if not llm:
        raise LookupError("LLM(%s) not found" % dialog.llm_id)
    else:
        max_tokens = (
            int(llm.max_tokens) if isinstance(llm.max_tokens, str) and llm.max_tokens is not None
            else llm.max_tokens if llm.max_tokens is not None
            else 2048
        )

    questions = [m['content'] for m in messages if m['role'] == "user"][-3:]

    # 获取知识库
    kbs_ids = dialog.kb_ids.split(",")
    kbs = requests_server.get_knowledge_by_ids(kbs_ids)
    # 确保 kbs 列表中的每个元素都是字典
    # kbs = [kb for kb in kbs]
    # 生成 embd_nms 列表
    if kbs is not None and len(kbs) != 0:
        embd_nms = list(set([kb.get('embd_id') for kb in kbs if kb is not None]))

        # 检查知识库是否使用不同的嵌入模型
        if len(embd_nms) != 1:
            yield {"answer": "**ERROR**: 知识库使用不同的嵌入模型.", "reference": []}
            return {"answer": "**ERROR**: 知识库使用不同的嵌入模型.", "reference": []}

        # 检查知识库是否为知识图谱
        # is_kg = all([kb['parser_id'] == ParserType.KG for kb in kbs])
        retr = settings.retrievaler  # if not is_kg else None # kg_retrievaler

        # 获取附件文档 ID
        attachments = kwargs["doc_ids"].split(",") if "doc_ids" in kwargs else None
        if "doc_ids" in messages[-1]:
            attachments = messages[-1]['doc_ids']
            for m in messages[:-1]:
                if "doc_ids" in m:
                    attachments.extend(m["doc_ids"])

        embd_mdl = LLMBundle(kwargs["tenant_id"], LLMType.EMBEDDING, embd_nms[0])

    # 根据 LLM 类型初始化聊天模型
    if llm_id2llm_type(dialog.llm_id) == "image2text":
        chat_mdl = LLMBundle(kwargs["tenant_id"], LLMType.IMAGE2TEXT, dialog.llm_id)
    else:
        chat_mdl = LLMBundle(kwargs["tenant_id"], LLMType.CHAT, dialog.llm_id)

    # 加载对话的提示配置
    prompt_config = dialog.prompt_config

    def get_field_map(kbs):
        conf = {}
        for k in kbs:
            if "parser_config" in k and k["parser_config"] and "field_map" in k["parser_config"]:
                conf.update(k.parser_config["field_map"])
        return conf

    field_map = get_field_map(kbs)
    # 初始化文本转语音模型为 None
    tts_mdl = None
    # 如果提示配置中启用了 TTS，初始化 TTS 模型
    if prompt_config.get("tts"):
        tts_mdl = LLMBundle(kwargs["tenant_id"], prompt_config.get("tts"), LLMType.TTS)

    # try to use sql if field mapping is good to go
    if field_map:
        logging.debug("Use SQL to retrieval:{}".format(questions[-1]))
        ans = use_sql(questions[-1], field_map, dialog.tenant_id, chat_mdl, prompt_config.get("quote", True))
        if ans:
            yield ans
            return
    # 遍历提示配置中的参数
    for p in prompt_config["parameters"]:
        if p["key"] == "knowledge":
            continue
        if p["key"] not in kwargs and not p["optional"]:
            raise KeyError("缺少参数: " + p["key"])
        if p["key"] not in kwargs:
            prompt_config["system"] = prompt_config["system"].replace(
                "{%s}" % p["key"], " ")

    # 如果有多轮对话且配置了多轮优化，将问题合并
    if len(questions) > 1 and prompt_config.get("refine_multiturn"):
        questions = [full_question(kwargs["tenant_id"], dialog.llm_id, messages)]
    else:
        questions = questions[-1:]

    refineQ_tm = timer()
    keyword_tm = timer()

    # 初始化重排序模型为 None
    rerank_mdl = None
    if dialog.rerank_id:
        rerank_mdl = LLMBundle(kwargs["tenant_id"], LLMType.RERANK, dialog.rerank_id)

    # 处理多轮对话的问题
    for _ in range(len(questions) // 2):
        questions.append(questions[-1])

    # 如果参数中没有知识参数，初始化知识库信息为空
    if "knowledge" not in [p["key"] for p in prompt_config["parameters"]]:
        kbinfos = {"total": 0, "chunks": [], "doc_aggs": []}
    else:
        # 如果启用了关键词提取，将关键词添加到问题中
        if prompt_config.get("keyword", False):
            questions[-1] += keyword_extraction(chat_mdl, questions[-1])
            keyword_tm = timer()

        # 获取租户 ID 列表
        es_index = list(set([kb["es_index"] for kb in kbs]))

        kbinfos = {"total": 0, "chunks": [], "doc_aggs": []}
        if len(es_index) != 0:
            # 检索相关知识
            kbinfos = retr.retrieval(" ".join(questions), embd_mdl, es_index, kbs_ids, 1, dialog.top_n,
                                     dialog.similarity_threshold,
                                     dialog.vector_similarity_weight,
                                     doc_ids=attachments,
                                     top=dialog.top_k, aggs=False, rerank_mdl=rerank_mdl)

    # 提取知识片段的内容
    # knowledges = [ck["content_with_weight"] for ck in kbinfos["chunks"]]
    knowledges = kb_prompt(kbinfos, max_tokens)

    logging.debug(
        "{}->{}".format(" ".join(questions), "\n->".join(knowledges)))
    retrieval_tm = timer()

    # 如果没有检索到知识且配置了空响应，返回空响应
    if not knowledges and prompt_config.get("empty_response") != '':
        empty_res = prompt_config["empty_response"]
        yield {"answer": empty_res, "reference": kbinfos, "audio_binary": tts(tts_mdl, empty_res)}
        return {"answer": prompt_config["empty_response"], "reference": kbinfos}

    # 将检索到的知识添加到参数中
    kwargs["knowledge"] = "\n\n------\n\n".join(knowledges)
    # 获取对话的模型设置
    gen_conf = dialog.llm_setting

    # 构建系统消息
    try:
        system_prompt = prompt_config["system"].format(**kwargs)
    except KeyError as original_err:
        missing_key = original_err.args[0]  # 提取缺失的键名
        error_msg = f"变量 '{missing_key}' 错误，目前系统仅支持 knowledge 变量"
        # 包装原异常并附加描述
        raise KeyError(error_msg) from original_err

    msg = [{"role": "system", "content": system_prompt}]
    # 添加用户消息
    msg.extend([{"role": m["role"], "content": re.sub(r"##\d+\$\$", "", m["content"])}
                for m in messages if m["role"] != "system"])
    # 调整消息以适应最大 token 数量
    used_token_count, msg = message_fit_in(msg, int(max_tokens * 0.97))
    assert len(msg) >= 2, f"message_fit_in 出现错误: {msg}"

    # 构建最终的提示
    prompt = msg[0]["content"]
    prompt += "\n\n### Query:\n%s" % " ".join(questions)

    # 调整生成配置中的最大 token 数量
    if "max_tokens" in gen_conf:
        gen_conf["max_tokens"] = min(
            gen_conf["max_tokens"],
            max_tokens - used_token_count)

    # 定义装饰答案的函数
    def decorate_answer(answer):
        nonlocal prompt_config, knowledges, kwargs, kbinfos, prompt, retrieval_tm
        refs = []

        # 如果有知识片段且启用了引用，插入引用
        if knowledges and (prompt_config.get("quote", True) and kwargs.get("quote", True)):
            answer, idx = retr.insert_citations(answer,
                                                [ck["content_ltks"]
                                                 for ck in kbinfos["chunks"]],
                                                [ck["vector"]
                                                 for ck in kbinfos["chunks"]],
                                                embd_mdl,
                                                tkweight=1 - dialog.vector_similarity_weight,
                                                vtweight=dialog.vector_similarity_weight)
            idx = set([kbinfos["chunks"][int(i)]["doc_id"] for i in idx])
            recall_docs = [
                d for d in kbinfos["doc_aggs"] if d["doc_id"] in idx]
            if not recall_docs: recall_docs = kbinfos["doc_aggs"]
            kbinfos["doc_aggs"] = recall_docs

            refs = deepcopy(kbinfos)
            for c in refs["chunks"]:
                if c.get("vector"):
                    del c["vector"]

        # 处理无效的 API 密钥
        if answer.lower().find("invalid key") >= 0 or answer.lower().find("invalid api") >= 0:
            answer += " 请在设置中设置设置 LLM API-Key"

        # 记录总时间
        done_tm = timer()
        prompt += "\n\n### Elapsed\n  - Refine Question: %.1f ms\n  - Keywords: %.1f ms\n  - Retrieval: %.1f ms\n  - LLM: %.1f ms" % (
            (refineQ_tm - st) * 1000, (keyword_tm - refineQ_tm) * 1000, (retrieval_tm - keyword_tm) * 1000,
            (done_tm - retrieval_tm) * 1000)

        return {"answer": answer, "reference": refs, "prompt": prompt}

    if dialog.do_refer == 0:
        prompt_config["quote"] = False

    # 如果启用流式响应
    if stream:
        last_ans = ""
        answer = ""
        for ans in chat_mdl.chat_streamly(prompt, msg[1:], gen_conf):
            answer = ans
            delta_ans = ans[len(last_ans):]

            # 如果delta_ans为空，跳过这次循环
            # if not delta_ans:
            #     continue

            # 当积累的文本达到一定长度时才发送
            # if num_tokens_from_string(delta_ans) >= 16:
            yield {"answer": answer, "reference": {}, "audio_binary": tts(tts_mdl, delta_ans)}
            last_ans = answer

        # 处理最后剩余的文本
        # delta_ans = answer[len(last_ans):]
        # if delta_ans:
        #     yield {"answer": answer, "reference": {}, "audio_binary": tts(tts_mdl, delta_ans)}
        yield decorate_answer(answer)
    else:
        # 获取最终答案
        answer = chat_mdl.chat(prompt, msg[1:], gen_conf)
        logging.info("User: {}|Assistant: {}".format(
            msg[-1]["content"], answer))
        res = decorate_answer(answer)
        res["audio_binary"] = tts(tts_mdl, answer)
        yield res


def use_sql(question, field_map, tenant_id, chat_mdl, quota=True):
    sys_prompt = "你是一个DBA。你需要这对以下表的字段结构，根据用户的问题列表，写出最后一个问题对应的SQL。"
    user_promt = """
表名：{}；
数据库表字段说明如下：
{}

问题如下：
{}
请写出SQL, 且只要SQL，不要有其他说明及文字。
""".format(
        index_name(tenant_id),
        "\n".join([f"{k}: {v}" for k, v in field_map.items()]),
        question
    )
    tried_times = 0

    def get_table():
        nonlocal sys_prompt, user_promt, question, tried_times
        sql = chat_mdl.chat(sys_prompt, [{"role": "user", "content": user_promt}], {
            "temperature": 0.06})
        print(user_promt, sql)
        logging.info(f"“{question}”==>{user_promt} get SQL: {sql}")
        sql = re.sub(r"[\r\n]+", " ", sql.lower())
        sql = re.sub(r".*select ", "select ", sql.lower())
        sql = re.sub(r" +", " ", sql)
        sql = re.sub(r"([;；]|```).*", "", sql)
        if sql[:len("select ")] != "select ":
            return None, None
        if not re.search(r"((sum|avg|max|min)\(|group by )", sql.lower()):
            if sql[:len("select *")] != "select *":
                sql = "select doc_id,docnm_kwd," + sql[6:]
            else:
                flds = []
                for k in field_map.keys():
                    if k in forbidden_select_fields4resume:
                        continue
                    if len(flds) > 11:
                        break
                    flds.append(k)
                sql = "select doc_id,docnm_kwd," + ",".join(flds) + sql[8:]

        print(f"“{question}” get SQL(refined): {sql}")

        logging.info(f"“{question}” get SQL(refined): {sql}")
        tried_times += 1
        return settings.retrievaler.sql_retrieval(sql, format="json"), sql

    tbl, sql = get_table()
    if tbl is None:
        return None
    if tbl.get("error") and tried_times <= 2:
        user_promt = """
        表名：{}；
        数据库表字段说明如下：
        {}

        问题如下：
        {}

        你上一次给出的错误SQL如下：
        {}

        后台报错如下：
        {}

        请纠正SQL中的错误再写一遍，且只要SQL，不要有其他说明及文字。
        """.format(
            index_name(tenant_id),
            "\n".join([f"{k}: {v}" for k, v in field_map.items()]),
            question, sql, tbl["error"]
        )
        tbl, sql = get_table()
        logging.info("TRY it again: {}".format(sql))

    logging.info("GET table: {}".format(tbl))
    print(tbl)
    if tbl.get("error") or len(tbl["rows"]) == 0:
        return None

    docid_idx = set([ii for ii, c in enumerate(
        tbl["columns"]) if c["name"] == "doc_id"])
    docnm_idx = set([ii for ii, c in enumerate(
        tbl["columns"]) if c["name"] == "docnm_kwd"])
    clmn_idx = [ii for ii in range(
        len(tbl["columns"])) if ii not in (docid_idx | docnm_idx)]

    # compose markdown table
    clmns = "|" + "|".join([re.sub(r"(/.*|（[^（）]+）)", "", field_map.get(tbl["columns"][i]["name"],
                                                                        tbl["columns"][i]["name"])) for i in
                            clmn_idx]) + ("|Source|" if docid_idx and docid_idx else "|")

    line = "|" + "|".join(["------" for _ in range(len(clmn_idx))]) + \
           ("|------|" if docid_idx and docid_idx else "")

    rows = ["|" +
            "|".join([rmSpace(str(r[i])) for i in clmn_idx]).replace("None", " ") +
            "|" for r in tbl["rows"]]
    if quota:
        rows = "\n".join([r + f" ##{ii}$$ |" for ii, r in enumerate(rows)])
    else:
        rows = "\n".join([r + f" ##{ii}$$ |" for ii, r in enumerate(rows)])
    rows = re.sub(r"T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+Z)?\|", "|", rows)

    if not docid_idx or not docnm_idx:
        logging.warning("SQL missing field: " + sql)
        return {
            "answer": "\n".join([clmns, line, rows]),
            "reference": {"chunks": [], "doc_aggs": []},
            "prompt": sys_prompt
        }

    docid_idx = list(docid_idx)[0]
    docnm_idx = list(docnm_idx)[0]
    doc_aggs = {}
    for r in tbl["rows"]:
        if r[docid_idx] not in doc_aggs:
            doc_aggs[r[docid_idx]] = {"doc_name": r[docnm_idx], "count": 0}
        doc_aggs[r[docid_idx]]["count"] += 1
    return {
        "answer": "\n".join([clmns, line, rows]),
        "reference": {"chunks": [{"doc_id": r[docid_idx], "docnm_kwd": r[docnm_idx]} for r in tbl["rows"]],
                      "doc_aggs": [{"doc_id": did, "doc_name": d["doc_name"], "count": d["count"]} for did, d in
                                   doc_aggs.items()]},
        "prompt": sys_prompt
    }


def kb_prompt(kbinfos, max_tokens):
    knowledges = [ck["content_with_weight"] for ck in kbinfos["chunks"]]
    used_token_count = 0
    chunks_num = 0
    for i, c in enumerate(knowledges):
        used_token_count += num_tokens_from_string(c)
        chunks_num += 1
        if max_tokens * 0.97 < used_token_count:
            knowledges = knowledges[:i]
            break

    doc2chunks = defaultdict(list)
    for i, ck in enumerate(kbinfos["chunks"]):
        if i >= chunks_num:
            break
        doc2chunks[ck["docnm_kwd"]].append(ck["content_with_weight"])

    knowledges = []
    for nm, chunks in doc2chunks.items():
        txt = f"Document: {nm} \nContains the following relevant fragments:\n"
        for i, chunk in enumerate(chunks, 1):
            txt += f"{i}. {chunk}\n"
        knowledges.append(txt)
    return knowledges


def relevant(tenant_id, llm_id, question, contents: list):
    if llm_id2llm_type(llm_id) == "image2text":
        chat_mdl = LLMBundle(tenant_id, LLMType.IMAGE2TEXT, llm_id)
    else:
        chat_mdl = LLMBundle(tenant_id, LLMType.CHAT, llm_id)
    prompt = """
        You are a grader assessing relevance of a retrieved document to a user question. 
        It does not need to be a stringent test. The goal is to filter out erroneous retrievals.
        If the document contains keyword(s) or semantic meaning related to the user question, grade it as relevant. 
        Give a binary score 'yes' or 'no' score to indicate whether the document is relevant to the question.
        No other words needed except 'yes' or 'no'.
    """
    if not contents: return False
    contents = "Documents: \n" + "   - ".join(contents)
    contents = f"Question: {question}\n" + contents
    if num_tokens_from_string(contents) >= chat_mdl.max_length - 4:
        contents = encoder.decode(encoder.encode(contents)[:chat_mdl.max_length - 4])
    ans = chat_mdl.chat(prompt, [{"role": "user", "content": contents}], {"temperature": 0.01})
    if ans.lower().find("yes") >= 0: return True
    return False


def rewrite(tenant_id, llm_id, question):
    if llm_id2llm_type(llm_id) == "image2text":
        chat_mdl = LLMBundle(tenant_id, LLMType.IMAGE2TEXT, llm_id)
    else:
        chat_mdl = LLMBundle(tenant_id, LLMType.CHAT, llm_id)
    prompt = """
        You are an expert at query expansion to generate a paraphrasing of a question.
        I can't retrieval relevant information from the knowledge base by using user's question directly.     
        You need to expand or paraphrase user's question by multiple ways such as using synonyms words/phrase, 
        writing the abbreviation in its entirety, adding some extra descriptions or explanations, 
        changing the way of expression, translating the original question into another language (English/Chinese), etc. 
        And return 5 versions of question and one is from translation.
        Just list the question. No other words are needed.
    """
    ans = chat_mdl.chat(prompt, [{"role": "user", "content": question}], {"temperature": 0.8})
    return ans


def keyword_extraction(chat_mdl, content, topn=3):
    prompt = f"""
Role: You're a text analyzer. 
Task: extract the most important keywords/phrases of a given piece of text content.
Requirements: 
  - Summarize the text content, and give top {topn} important keywords/phrases.
  - The keywords MUST be in language of the given piece of text content.
  - The keywords are delimited by ENGLISH COMMA.
  - Keywords ONLY in output.

### Text Content 
{content}

"""
    msg = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": "Output: "}
    ]
    _, msg = message_fit_in(msg, chat_mdl.max_length)
    kwd = chat_mdl.chat(prompt, msg[1:], {"temperature": 0.2})
    if isinstance(kwd, tuple):
        kwd = kwd[0]
    kwd = re.sub(r"<think>.*</think>", "", kwd, flags=re.DOTALL)
    if kwd.find("**ERROR**") >= 0:
        return ""
    return kwd


def runtime_exception_extraction(chat_mdl, content, topn=1):
    prompt = f"""
Role: 你是一个模型分析专家. 
Task: 根据给出的异常信息给出模型异常的最可能的原因.
Requirements: 
  - 分析异常内容, 并给出最可能 {topn} 个问题原因.
  - 给出的结果应该以中文返回，并不要超过20个字.
  - 问题原因需要展示给普通客户，请返回通俗易理解的回答

### Text Content 
{content}

"""
    msg = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": "Output: "}
    ]
    _, msg = message_fit_in(msg, chat_mdl.max_length)
    kwd = chat_mdl.chat(prompt, msg[1:], {"temperature": 0.2})
    if isinstance(kwd, tuple):
        kwd = kwd[0]
    if kwd.find("**ERROR**") >= 0:
        return ""
    return kwd


def runtime_ocr_typesetting(chat_mdl, content):
    demo = """
    [{"coordinate":[[148.0,734.0],[362.0,738.0],[361.0,780.0],[147.0,776.0]],"similarity":0.9947379231452942,"word":"姓名张三"},{"coordinate":[[139.0,791.0],[434.0,811.0],[431.0,853.0],[136.0,833.0]],"similarity":0.9967756271362305,"word":"性别男民族汉"},{"coordinate":[[129.0,851.0],[497.0,879.0],[494.0,919.0],[126.0,891.0]],"similarity":0.9955900311470032,"word":"出生1999年01月01日"},{"coordinate":[[115.0,917.0],[565.0,951.0],[562.0,991.0],[112.0,957.0]],"similarity":0.9937455654144287,"word":"住址贵州省威宁彝族回族苗族"},{"coordinate":[[207.0,969.0],[561.0,997.0],[558.0,1037.0],[203.0,1009.0]],"similarity":0.9815307855606079,"word":"自治县黑土河镇新华村新"},{"coordinate":[[196.0,1011.0],[303.0,1021.0],[299.0,1065.0],[191.0,1055.0]],"similarity":0.9631348252296448,"word":"龙一组"},{"coordinate":[[88.0,1085.0],[805.0,1153.0],[801.0,1193.0],[84.0,1125.0]],"similarity":0.9950335621833801,"word":"公民身份号码522427199901015678"},{"coordinate":[[1006.0,1279.0],[1077.0,1266.0],[1079.0,1307.0],[1014.0,1320.0]],"similarity":0.9562948942184448,"word":"21:3"}]
    """
    prompt = f"""
Role: 你是一个证件识别助手（包含身份证、营业职照、银行基本存款账户信息、银行开户许可证、）. 
Task: 将ocr提取到的文本重新排版，需要对ocr结果进行排版并提取出要素信息，并返回markdown格式的内容
Requirements: 
    - 每个信息对（如“姓名：张三”）单独一行。
    - 对换行的连续文本进行合并。
    - 排版时排除干扰信息（如坐标、相似度等）。
    - 对错别字进行更正。
    - 排除干扰字符
    - 对于没有提取到的信息对，不要返回
    - 没有提取到任何证照相关数据，返回"未识别到证照数据，请上传正确清晰的证照图片"，不能将input_example作为结果输出
    - 除了标题和信息对，不返回其他信息
input_example:
    {demo}
output_example:
    # 身份证信息
    - 姓名: 张三
    - 性别: 男
    - 民族: 汉
    - 出生: 1999年01月01日
    - 住址: 贵州省贵阳市白云区白云街道云城尚品A5片区8东18-01
    - 公民身份证号码: 522427199901015678
item:
    身份证:(姓名|性别|民族|出生|住址|公民身份证号码)
    营业职照:(统一社会信用代码|证照编号|名称|类型|法定代表人|注册资本|成立日期|营业期限|住所|经营范围|登记机关(公章或文字，需要排版)|签字日期)
    基本存款账户信息:(银行名称|账户名称|账户号码|开户银行|法定代表人(单位负责人)|基本存款账户编号|签字日期|登记机关(公章或文字，需要排版))
    开户许可证:(核准号|编号|许可证正文|发证机关(盖章)(公章或文字，需要排版)|签字日期)


### Text Content 
{content}

"""
    msg = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": "Output: "}
    ]
    _, msg = message_fit_in(msg, chat_mdl.max_length)
    kwd = chat_mdl.chat(prompt, msg[1:], {"temperature": 0.2})
    if isinstance(kwd, tuple):
        kwd = kwd[0]
    if kwd.find("**ERROR**") >= 0:
        return ""
    return kwd


def question_proposal(chat_mdl, content, topn=3):
    prompt = f"""
Role: You're a text analyzer. 
Task:  propose {topn} questions about a given piece of text content.
Requirements: 
  - Understand and summarize the text content, and propose top {topn} important questions.
  - The questions SHOULD NOT have overlapping meanings.
  - The questions SHOULD cover the main content of the text as much as possible.
  - The questions MUST be in language of the given piece of text content.
  - One question per line.
  - Question ONLY in output.

### Text Content 
{content}

"""
    msg = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": "Output: "}
    ]
    _, msg = message_fit_in(msg, chat_mdl.max_length)
    kwd = chat_mdl.chat(prompt, msg[1:], {"temperature": 0.2})
    if isinstance(kwd, tuple):
        kwd = kwd[0]
    kwd = re.sub(r"<think>.*</think>", "", kwd, flags=re.DOTALL)
    if kwd.find("**ERROR**") >= 0:
        return ""
    return kwd


def full_question(tenant_id, llm_id, messages, language=None):
    if llm_id2llm_type(llm_id) == "image2text":
        chat_mdl = LLMBundle(tenant_id, llm_id, LLMType.IMAGE2TEXT)
    else:
        chat_mdl = LLMBundle(tenant_id, llm_id, LLMType.CHAT)
    conv = []
    for m in messages:
        if m["role"] not in ["user", "assistant"]:
            continue
        conv.append("{}: {}".format(m["role"].upper(), m["content"]))
    conv = "\n".join(conv)
    today = datetime.date.today().isoformat()
    yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    tomorrow = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    prompt = f"""
Role: A helpful assistant

Task and steps:
    1. Generate a full user question that would follow the conversation.
    2. If the user's question involves relative date, you need to convert it into absolute date based on the current date, which is {today}. For example: 'yesterday' would be converted to {yesterday}.

Requirements & Restrictions:
  - If the user's latest question is completely, don't do anything, just return the original question.
  - DON'T generate anything except a refined question."""
    if language:
        prompt += f"""
  - Text generated MUST be in {language}."""
    else:
        prompt += """
  - Text generated MUST be in the same language of the original user's question.
"""
    prompt += f"""

######################
-Examples-
######################

# Example 1
## Conversation
USER: What is the name of Donald Trump's father?
ASSISTANT:  Fred Trump.
USER: And his mother?
###############
Output: What's the name of Donald Trump's mother?

------------
# Example 2
## Conversation
USER: What is the name of Donald Trump's father?
ASSISTANT:  Fred Trump.
USER: And his mother?
ASSISTANT:  Mary Trump.
User: What's her full name?
###############
Output: What's the full name of Donald Trump's mother Mary Trump?

------------
# Example 3
## Conversation
USER: What's the weather today in London?
ASSISTANT:  Cloudy.
USER: What's about tomorrow in Rochester?
###############
Output: What's the weather in Rochester on {tomorrow}?

######################
# Real Data
## Conversation
{conv}
###############
    """
    ans = chat_mdl.chat(prompt, [{"role": "user", "content": "Output: "}], {"temperature": 0.2})
    ans = re.sub(r"^.*</think>", "", ans, flags=re.DOTALL)
    return ans if ans.find("**ERROR**") < 0 else messages[-1]["content"]


def tts(tts_mdl, text):
    if not tts_mdl or not text: return
    bin = b""
    for chunk in tts_mdl.tts(text):
        bin += chunk
    return binascii.hexlify(bin).decode("utf-8")

# def ask(question, kb_ids, tenant_id):
#     # kbs = KnowledgebaseService.get_by_ids(kb_ids)
#     embd_nms = list(set([kb.embd_id for kb in kbs]))
#
#     is_kg = all([kb.parser_id == ParserType.KG for kb in kbs])
#     retr = retrievaler if not is_kg else None # kg_retrievaler
#
#     embd_mdl = LLMBundle(tenant_id, LLMType.EMBEDDING, embd_nms[0])
#     chat_mdl = LLMBundle(tenant_id, LLMType.CHAT)
#     max_tokens = chat_mdl.max_length
#
#     kbinfos = retr.retrieval(question, embd_mdl, tenant_id, kb_ids, 1, 12, 0.1, 0.3, aggs=False)
#     knowledges = [ck["content_with_weight"] for ck in kbinfos["chunks"]]
#
#     used_token_count = 0
#     for i, c in enumerate(knowledges):
#         used_token_count += num_tokens_from_string(c)
#         if max_tokens * 0.97 < used_token_count:
#             knowledges = knowledges[:i]
#             break
#
#     prompt = """
#     Role: You're a smart assistant. Your name is Miss R.
#     Task: Summarize the information from knowledge bases and answer user's question.
#     Requirements and restriction:
#       - DO NOT make things up, especially for numbers.
#       - If the information from knowledge is irrelevant with user's question, JUST SAY: Sorry, no relevant information provided.
#       - Answer with markdown format text.
#       - Answer in language of user's question.
#       - DO NOT make things up, especially for numbers.
#
#     ### Information from knowledge bases
#     %s
#
#     The above is information from knowledge bases.
#
#     """%"\n".join(knowledges)
#     msg = [{"role": "user", "content": question}]
#
#     def decorate_answer(answer):
#         nonlocal knowledges, kbinfos, prompt
#         answer, idx = retr.insert_citations(answer,
#                                            [ck["content_ltks"]
#                                             for ck in kbinfos["chunks"]],
#                                            [ck["vector"]
#                                             for ck in kbinfos["chunks"]],
#                                            embd_mdl,
#                                            tkweight=0.7,
#                                            vtweight=0.3)
#         idx = set([kbinfos["chunks"][int(i)]["doc_id"] for i in idx])
#         recall_docs = [
#             d for d in kbinfos["doc_aggs"] if d["doc_id"] in idx]
#         if not recall_docs: recall_docs = kbinfos["doc_aggs"]
#         kbinfos["doc_aggs"] = recall_docs
#         refs = deepcopy(kbinfos)
#         for c in refs["chunks"]:
#             if c.get("vector"):
#                 del c["vector"]
#
#         if answer.lower().find("invalid key") >= 0 or answer.lower().find("invalid api") >= 0:
#             answer += " Please set LLM API-Key in 'User Setting -> Model Providers -> API-Key'"
#         return {"answer": answer, "reference": refs}
#
#     answer = ""
#     for ans in chat_mdl.chat_streamly(prompt, msg, {"temperature": 0.1}):
#         answer = ans
#         yield {"answer": answer, "reference": {}}
#     yield decorate_answer(answer)
