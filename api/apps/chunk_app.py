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
import datetime
import json
import re

import xxhash
# from elasticsearch_dsl import Q
from flask import request

from api import settings
from api.db import LLMType, ParserType
from api.db.services.llm_service import LLMBundle
from api.utils.api_utils import get_json_result
from api.utils.api_utils import server_error_response, get_data_error_result, validate_request
from check_license import license_required
from rag.app.qa import rmPrefix, beAdoc
from rag.app.tag import label_question_v1
from rag.llm import EmbeddingModel
from rag.nlp import search, rag_tokenizer
from rag.prompts import keyword_extraction
from rag.utils import rmSpace


@manager.route('/list', methods=['POST'])
@validate_request("doc_id")
@license_required
def list_chunk() -> object:
    """
    查询分块列表,
    doc_id 文档ID
    kb_id 知识库ID,此处用作索引
    @return:
    """

    req = request.json
    doc_id = req["doc_id"]
    kb_id = req["kb_id"]
    page = int(req.get("page", 1))
    size = int(req.get("size", 30))
    question = req.get("keywords", "")
    try:
        query = {
            "doc_ids": [doc_id], "page": page, "size": size, "question": question, "sort": True
        }
        if "available_int" in req:
            query["available_int"] = int(req["available_int"])
        sres = settings.retrievaler.search(query, search.index_name(kb_id), [str(kb_id)], highlight=True)
        res = {"total": sres.total, "chunks": []}
        for id in sres.ids:
            d = {
                "chunk_id": id,
                "content_with_weight": rmSpace(sres.highlight[id]) if question and id in sres.highlight else sres.field[
                    id].get(
                    "content_with_weight", ""),
                "doc_id": sres.field[id]["doc_id"],
                "docnm_kwd": sres.field[id]["docnm_kwd"],
                # "important_kwd": sres.field[id].get("important_kwd", []),
                # "question_kwd": sres.field[id].get("question_kwd", []),
                "important_kwd": sres.field[id].get("important_kwd", "").split("\t") if isinstance(
                    sres.field[id].get("important_kwd"), str) else sres.field[id].get("important_kwd", []),
                "question_kwd": sres.field[id].get("question_kwd", "").split("\t") if isinstance(
                    sres.field[id].get("question_kwd"), str) else sres.field[id].get("question_kwd", []),
                "image_id": sres.field[id].get("img_id", ""),
                "available_int": int(sres.field[id].get("available_int", 1)),
                "positions": sres.field[id].get("position_int", []),
                "img_url": sres.field[id].get("img_url", "")
            }
            assert isinstance(d["positions"], list)
            assert len(d["positions"]) == 0 or (isinstance(d["positions"][0], list) and len(d["positions"][0]) == 5)
            res["chunks"].append(d)
        return get_json_result(data=res)
    except Exception as e:
        if str(e).find("not_found") > 0:
            return get_json_result(data=False, msg=f'No chunk found!',
                                   code=settings.RetCode.DATA_ERROR)
        return server_error_response(e)


@manager.route('/get', methods=['GET'])  # noqa: F821
def get():
    chunk_id = request.args["chunk_id"]
    kb_id = request.args["kb_id"]
    try:
        chunk = settings.docStoreConn.get(chunk_id, search.index_name(kb_id), [str(kb_id)])
        if chunk is None:
            return server_error_response(Exception("Chunk not found"))

        k = []
        for n in chunk.keys():
            if re.search(r"(_vec$|_sm_|_tks|_ltks)", n):
                k.append(n)
        for n in k:
            del chunk[n]
        return get_json_result(data=chunk)
    except Exception as e:
        if str(e).find("NotFoundError") >= 0:
            return get_json_result(data=False, msg='Chunk not found!',
                                   code=settings.RetCode.DATA_ERROR)
        return server_error_response(e)


@manager.route('/content', methods=['POST'])
@validate_request("doc_id")
@license_required
def content_chunk() -> object:
    """
    查询分块列表,
    doc_id 文档ID
    kb_id 知识库ID,此处用作索引
    @return:
    """
    req = request.json
    doc_id = req["doc_id"]
    kb_id = req["kb_id"]
    page = int(req.get("page", 1))
    size = int(req.get("size", 30))
    question = req.get("keywords", "")

    try:
        query = {
            "doc_ids": [doc_id], "page": page, "size": size, "question": question, "sort": True
        }
        if "available_int" in req:
            query["available_int"] = int(req["available_int"])
        sres = settings.retrievaler.search(query, search.index_name(kb_id), [str(kb_id)], highlight=True)
        res = []
        for id in sres.ids:
            res.append(rmSpace(sres.highlight[id]) if question and id in sres.highlight else sres.field[
                id].get(
                "content_with_weight", ""))
        return get_json_result(data=res)
    except Exception as e:
        if str(e).find("not_found") > 0:
            return get_json_result(data=False, msg=f'No chunk found!',
                                   code=settings.RetCode.DATA_ERROR)
        return server_error_response(e)


@manager.route('/switch', methods=['POST'])
@validate_request("chunk_ids", "available_int", "doc_id", "kb_id")
@license_required
def switch():
    """
    修改分块可用情况,
    doc_id 文档ID
    chunk_ids 分块ID
    kb_id 知识库ID,此处用作索引
    available_int 可用状态
    @return:
    """

    req = request.json
    try:
        for cid in req["chunk_ids"]:
            if not settings.docStoreConn.update({"id": cid},
                                                {"available_int": int(req["available_int"])},
                                                search.index_name(req["kb_id"]),
                                                req["kb_id"]):
                return get_data_error_result(msg="Index updating failure")
        return get_json_result(data=True)
    except Exception as e:
        return server_error_response(e)


@manager.route('/rm', methods=['POST'])
@validate_request("chunk_ids", "doc_id", "kb_id")
@license_required
def rm() -> object:
    """
    删除分块,
    doc_id 文档ID
    chunk_ids 分块ID
    kb_id 知识库ID,此处用作索引
    @return:
    """
    req = request.json
    try:

        if not settings.docStoreConn.delete({"id": req["chunk_ids"]}, search.index_name(req["kb_id"]), req["kb_id"]):
            return get_data_error_result(msg="Index updating failure")
        return get_json_result(data=True)
    except Exception as e:
        return server_error_response(e)


@manager.route('/save', methods=['POST'])
@validate_request("kb_id", "fid", "embd_id", "doc_id", "doc_name", "content_with_weight")
@license_required
def create_or_update():
    """
    创建或者更新文件块
    chunk_id: chunk_id
    kb_id: 知识库ID，也是索引ID
    fid: 模型工厂ID
    embd_id: 嵌入模型ID
    doc_id: 文档ID
    doc_name: 文档名称
    content_with_weight: 加权文档
    important_kwd: 文档关键字
    @return:
    """

    req = request.json
    chunk_id = req.get("chunk_id", None)
    kb_id = req["kb_id"]
    fid = req["fid"]
    embd_id = req.get("embd_id")
    doc_id = req.get("doc_id")
    doc_name = req.get("doc_name")
    content_with_weight = req.get("content_with_weight")
    important_kwd = req.get("important_kwd", [])
    question_kwd = req.get("question_kwd", [])
    d = {"id": chunk_id, "content_ltks": rag_tokenizer.tokenize(req["content_with_weight"]),
         "content_with_weight": content_with_weight}
    d["content_sm_ltks"] = rag_tokenizer.fine_grained_tokenize(d["content_ltks"])
    d["important_kwd"] = important_kwd
    d["important_tks"] = rag_tokenizer.tokenize(" ".join(req.get("important_kwd", [])))
    d["question_kwd"] = question_kwd
    d["question_tks"] = rag_tokenizer.tokenize("\n".join(req.get("question_kwd", [])))
    d["create_time"] = str(datetime.datetime.now()).replace("T", " ")[:19]
    d["create_timestamp_flt"] = datetime.datetime.now().timestamp()
    if "tag_kwd" in req:
        d["tag_kwd"] = req["tag_kwd"]
    if "tag_feas" in req:
        d["tag_feas"] = req["tag_feas"]
    if "available_int" in req:
        d["available_int"] = req["available_int"]

    try:
        d["kb_id"] = kb_id
        d["docnm_kwd"] = doc_name
        d["title_tks"] = doc_name
        d["doc_id"] = doc_id
        model_config = {
            "llm_factory": fid,
            "api_key": "",
            "llm_name": embd_id,
            "api_base": ""
        }
        embd_mdl = EmbeddingModel[model_config["llm_factory"]](
            model_config["api_key"], model_config["llm_name"], base_url=model_config["api_base"]
        )
        if "parser_id" in req and req['parser_id'] == ParserType.QA:
            arr = [
                t for t in re.split(
                    r"[\n\t]",
                    req["content_with_weight"]) if len(t) > 1]
            q, a = rmPrefix(arr[0]), rmPrefix("\n".join(arr[1:]))
            d = beAdoc(d, q, a, not any(
                [rag_tokenizer.is_chinese(t) for t in q + a]))
        v, c = embd_mdl.encode(
            [doc_name, req["content_with_weight"] if not d["question_kwd"] else "\n".join(d["question_kwd"])])
        v = 0.1 * v[0] + 0.9 * v[1]
        d["q_%d_vec" % len(v)] = v.tolist()
        if chunk_id:
            settings.docStoreConn.update({"id": req["chunk_id"]}, d, search.index_name(kb_id), kb_id)
        else:
            d["id"] = xxhash.xxh64((req["content_with_weight"] + str(req["doc_id"])).encode("utf-8")).hexdigest()
            settings.docStoreConn.insert([d], search.index_name(kb_id), kb_id)
        return get_json_result(data={"chunk_id": chunk_id})
    except Exception as e:
        return server_error_response(e)


@manager.route('/retrieval_test', methods=['POST'])  # noqa: F821
@validate_request("kb_id", "question", "fid", "embd_id")
def retrieval_test():
    req = request.json
    page = int(req.get("page", 1))
    size = int(req.get("size", 30))
    fid = req.get("fid")
    embd_id = req.get("embd_id")
    llm_id = req.get("llm_id")
    question = req["question"]
    kb_ids = req["kb_id"]
    tag_kb_ids = req.get("tag_kb_ids", [])
    topn_tags = req.get("topn_tags", 3)
    if isinstance(kb_ids, str):
        kb_ids = [kb_ids]
    doc_ids = req.get("doc_ids", [])
    similarity_threshold = float(req.get("similarity_threshold", 0.0))
    vector_similarity_weight = float(req.get("vector_similarity_weight", 0.3))
    use_kg = req.get("use_kg", False)
    top = int(req.get("top_k", 1024))
    tenant_ids = kb_ids

    try:
        model_config = {
            "llm_factory": fid,
            "api_key": "",
            "llm_name": embd_id,
            "api_base": ""
        }
        embd_mdl = LLMBundle("1", LLMType.EMBEDDING.value, model_config["llm_name"])
        rerank_mdl = None
        if req.get("rerank_id"):
            rerank_mdl = LLMBundle("1", LLMType.RERANK.value, llm_name=req["rerank_id"])

        if req.get("keyword", False):
            chat_mdl = LLMBundle(kb_ids, LLMType.CHAT, llm_id)
            question += keyword_extraction(chat_mdl, question)

        labels = label_question_v1(question, tag_kb_ids, kb_ids, topn_tags)
        ranks = settings.retrievaler.retrieval(question, embd_mdl, tenant_ids, kb_ids, page, size,
                                               similarity_threshold, vector_similarity_weight, top,
                                               doc_ids, rerank_mdl=rerank_mdl, highlight=req.get("highlight"),
                                               rank_feature=labels
                                               )
        if use_kg:
            ck = settings.kg_retrievaler.retrieval(question,
                                                   tenant_ids,
                                                   kb_ids,
                                                   embd_mdl,
                                                   LLMBundle(kb_ids[0], LLMType.CHAT, llm_id))
            if ck["content_with_weight"]:
                ranks["chunks"].insert(0, ck)

        for c in ranks["chunks"]:
            c.pop("vector", None)
        ranks["labels"] = labels

        return get_json_result(data=ranks)
    except Exception as e:
        if str(e).find("not_found") > 0:
            return get_json_result(data=False, msg='No chunk found! Check the chunk status please!',
                                   code=settings.RetCode.DATA_ERROR)
        return server_error_response(e)


@manager.route('/knowledge_graph', methods=['GET'])  # noqa: F821
def knowledge_graph():
    doc_id = request.args["doc_id"]
    kb_id = request.args["kb_id"]
    doc_id = request.args["doc_id"]
    req = {
        "doc_ids": [doc_id],
        "knowledge_graph_kwd": ["graph", "mind_map"]
    }
    sres = settings.retrievaler.search(req, search.index_name(kb_id), [str(kb_id)])
    obj = {"graph": {}, "mind_map": {}}
    for id in sres.ids[:2]:
        ty = sres.field[id]["knowledge_graph_kwd"]
        try:
            content_json = json.loads(sres.field[id]["content_with_weight"])
        except Exception:
            continue

        if ty == 'mind_map':
            node_dict = {}

            def repeat_deal(content_json, node_dict):
                if 'id' in content_json:
                    if content_json['id'] in node_dict:
                        node_name = content_json['id']
                        content_json['id'] += f"({node_dict[content_json['id']]})"
                        node_dict[node_name] += 1
                    else:
                        node_dict[content_json['id']] = 1
                if 'children' in content_json and content_json['children']:
                    for item in content_json['children']:
                        repeat_deal(item, node_dict)

            repeat_deal(content_json, node_dict)

        obj[ty] = content_json

    return get_json_result(data=obj)
