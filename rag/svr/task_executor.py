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
import copy
import faulthandler
import json
import os
import random
import re
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
from io import BytesIO
from multiprocessing.context import TimeoutError
from timeit import default_timer as timer
from typing import Optional

import numpy as np
import torch
import trio
import xxhash

from api import settings
from api.db import ParserType, LLMType
from api.db.services.dialog_service import keyword_extraction, question_proposal, runtime_exception_extraction
from api.db.services.llm_service import LLMBundle
from api.utils import get_base_config
from deepdoc.format import watermark
from graphrag.general.index import run_graphrag
from graphrag.utils import get_llm_cache, chat_limiter, set_llm_cache, get_tags_from_cache, set_tags_to_cache
from rag.app import laws, paper, presentation, manual, qa, table, book, resume, picture, naive, one, audio, \
    email, tag
from rag.nlp import search, rag_tokenizer
from rag.prompts import content_tagging
from rag.raptor import RecursiveAbstractiveProcessing4TreeOrganizedRetrieval as Raptor
from rag.settings import task_logger, TAG_FLD, PAGERANK_FLD
# from graphrag.general.index import WithCommunity, WithResolution, Dealer
from rag.svr import requests_server
from rag.utils import num_tokens_from_string, truncate
# from rag.utils.es_conn import ELASTICSEARCH
from rag.utils.storage_factory import STORAGE_IMPL

FACTORY = {
    "general": naive,
    ParserType.NAIVE.value: naive,
    ParserType.PAPER.value: paper,
    ParserType.BOOK.value: book,
    ParserType.PRESENTATION.value: presentation,
    ParserType.MANUAL.value: manual,
    ParserType.LAWS.value: laws,
    ParserType.QA.value: qa,
    ParserType.TABLE.value: table,
    ParserType.RESUME.value: resume,
    ParserType.PICTURE.value: picture,
    ParserType.ONE.value: one,
    ParserType.AUDIO.value: audio,
    ParserType.EMAIL.value: email,
    ParserType.KG.value: naive,
    ParserType.TAG.value: tag
}

MAX_CONCURRENT_TASKS = int(os.environ.get('MAX_CONCURRENT_TASKS', "5"))
MAX_CONCURRENT_CHUNK_BUILDERS = int(os.environ.get('MAX_CONCURRENT_CHUNK_BUILDERS', "1"))
task_limiter = trio.CapacityLimiter(MAX_CONCURRENT_TASKS)
chunk_limiter = trio.CapacityLimiter(MAX_CONCURRENT_CHUNK_BUILDERS)


# 任务取消异常
class TaskCancelException(Exception):
    pass


@dataclass
class TaskStatus:
    """
    @param current_step：当前执行步骤名称
    @param last_report_time：最后状态上报时间戳
    @param is_running：任务是否正在运行
    @param lock：线程锁，保证状态修改的原子性
    """
    current_step: str = "未开始"
    last_report_time: float = field(default_factory=time.time)
    is_running: bool = False
    lock: threading.Lock = field(default_factory=threading.Lock)


def _set_progress(task_id, doc_id=None, kb_id=None, from_page=0, to_page=-1, prog=None, msg="处理中...",
                  chunk_count=None, tk_count=None, duration=0, is_heartbeat=False):
    """
    回调函数，调用java接口保存调用结果
    :param task_id: 任务ID
    :param doc_id: 任务ID
    :param kb_id: 知识库ID,用作es索引
    :param from_page: 开始页
    :param to_page: 结束页
    :param prog: 进度
    :param msg: 消息
    :param chunk_count: 分块数量
    :param tk_count: token数量
    :param duration: 耗时
    :param is_heartbeat: 是否为心跳信息
    """
    # 表示任务处于解析过程中, 每次回调均需要检查任务是否取消
    if prog is None or 0 < prog < 1:
        if check_and_return_if_cancelled(task_id):
            raise TaskCancelException("任务已经手动取消")
    if not is_heartbeat and len(msg) > 0:
        reporter.update_step(msg)
    if prog:
        prog = round(prog, 4)
    # 组装响应字典
    data = {
        "task_id": task_id,
        "prog": prog,
        "msg": msg,
        "chunk_count": chunk_count,
        "tk_count": tk_count,
        "duration": int(float(duration))
    }
    task_logger.info(f"解析进度回调：文档ID:{doc_id},任务ID:{task_id},from_page:{from_page},"
                     f"to_page:{to_page},进度:{prog},解析消息:{msg},解析大小:{chunk_count}，token数:{tk_count}")
    # 回调失败,无论是网络问题还是解析任务被删除,知识库删除,都应该立即停止任务
    if not requests_server.report_task_process(data):
        # ELASTICSEARCH.deleteByQuery(Q("match", doc_id=doc_id), idxnm=search.index_name(kb_id))
        # settings.docStoreConn.deleteIdx(indexName=search.index_name(kb_id), knowledgebaseId="")
        # settings.docStoreConn.delete({"doc_id": doc_id}, search.index_name(kb_id), kb_id)
        task_logger.error("回调失败task:{}：停止任务解析".format(task_id))
        raise Exception(f"回调失败task_id:{task_id},doc_id:{doc_id}")


class TaskReporter:
    def __init__(self, report_interval: int = 60):
        """
        @param report_interval: 上报时间间隔,60秒进行一次心跳检测,用于检测任务进程是否发生崩溃
        """
        self.chunk_count = None
        self.token_count = None
        self.task_id = None
        self.doc_id = None
        self.kb_id = None
        self.from_page = None
        self.to_page = None
        self.call_reporter = None
        self.start_time = None
        self.report_interval = report_interval
        self.status = TaskStatus()
        self.heartbeat_thread: Optional[threading.Thread] = None
        self.stop_event = threading.Event()

    def fill_new_task_meta_data(self,
                                doc_id: str,
                                kb_id: str,
                                task_id: str,
                                from_page: int,
                                to_page: int = -1):
        """
        初始化任务元数据信息,用于切换调度任务上下文
        @param doc_id: 文档ID
        @param kb_id: 知识库ID
        @param task_id: 任务ID
        @param from_page: 解析起始页
        @param to_page: 解析结束页,默认-1,最后一页
        @param to_page: 解析结束页,默认-1,最后一页
        """
        self.task_id = task_id
        self.doc_id = doc_id
        self.kb_id = kb_id
        self.from_page = from_page
        self.to_page = to_page
        self.start_time = timer()
        self.status.is_running = True
        self.token_count = 0
        self.chunk_count = 0

    def clear_task_meta_data(self):
        """
        任务结束后，清除任务元数据信息，避免多余回调
        """
        self.task_id = None
        self.doc_id = None
        self.kb_id = None
        self.from_page = None
        self.to_page = None
        self.start_time = None
        self.status.is_running = True
        self.token_count = 0
        self.chunk_count = 0

    def send_report(self, is_heart=False, prog=None, msg="", chunk_count=None, tk_count=None):
        """实际的状态上报方法（需根据业务实现）"""
        if self.task_id is None:
            return
        duration = get_time_gap(start=self.start_time)
        self.call_reporter = partial(_set_progress, doc_id=self.doc_id, kb_id=self.kb_id, task_id=self.task_id,
                                     from_page=self.from_page, to_page=self.to_page)
        self.call_reporter(prog=prog, msg=msg, chunk_count=chunk_count, tk_count=tk_count, duration=duration,
                           is_heartbeat=is_heart)

    def _heartbeat_loop(self):
        """心跳线程主循环"""
        while not self.stop_event.wait(self.report_interval):
            with self.status.lock:
                if not self.status.is_running:
                    break
                if self.task_id is None:
                    continue
                try:
                    self.send_report(is_heart=True, msg=f"【{self.status.current_step}】任务心跳检测...")
                    task_logger.info(
                        f"[心跳检测] {self.task_id},时间间隔{time.time() - self.status.last_report_time} | 步骤: "
                        f"{self.status.current_step} | 任务活跃: {self.status.is_running}")
                except Exception as e:
                    task_logger.warning(f"心跳检测失败，请检查回调任务:{str(e)}")

    def update_step(self, step_name: str):
        """更新执行步骤"""
        with self.status.lock:
            self.status.current_step = step_name
            self.status.last_report_time = time.time()

    @contextmanager
    def task_context(self):
        """上下文管理器用于异常处理"""
        try:
            with self.status.lock:
                self.status.is_running = True
            self.heartbeat_thread = threading.Thread(
                target=self._heartbeat_loop, daemon=True)
            self.heartbeat_thread.start()
            yield self
        except Exception as e:
            with self.status.lock:
                self.status.current_step = f"任务异常: {str(e)}"
            self.send_report(msg=f"解析异常: {self.status.current_step}")
            raise
        finally:
            self.stop_event.set()
            with self.status.lock:
                self.status.is_running = False
            if self.heartbeat_thread:
                self.heartbeat_thread.join(timeout=2)


async def get_storage_binary(bucket, name):
    """
    获取minio文件二进制流
    :param bucket:
    :param name:
    :return:
    """
    return await trio.to_thread.run_sync(lambda: STORAGE_IMPL.get(bucket, name))


async def build_chunks(one_task):
    """
    解析文件并保存到 Elasticsearch
    :param one_task: 任务详细数据
    :return: 处理后的文档列表
    """
    kb_id = one_task['kb_id']
    doc_id = one_task['doc_id']
    from_page = one_task['from_page']
    to_page = one_task['to_page']
    parser_id = one_task['parser_id']
    bucket = one_task['bucket']
    name = one_task['name']
    location = one_task['location']
    parser_config = json.loads(one_task['parser_config'])
    language = one_task['language']
    tenant_id = one_task['tenant_id']
    llm_type = "chat"
    global llm_name_or_id
    llm_id = llm_name_or_id

    # 获取相应的解析器工厂
    chunker = FACTORY[parser_id.lower()]

    try:
        st = timer()
        binary = await get_storage_binary(bucket, location)
        task_logger.info("从 MinIO 获取文件耗时({}秒)：{}/{}".format(timer() - st, location, name))
    except TimeoutError as te:
        task_logger.exception("从 MinIO 获取文件超时")
        # 捕获超时错误，更新进度并记录日志
        reporter.send_report(prog=-1, msg="服务器内部错误：从 MinIO 获取文件超时，请重试。")
        raise
    except Exception as e:
        task_logger.exception("无法在 MinIO 中找到文件")
        # 捕获其他异常，检查错误信息，给出相应提示
        if re.search("(No such file|not found)", str(e)):
            reporter.send_report(prog=-1, msg="无法在 MinIO 中找到文件 <%s>，请重试。" % location)
        else:
            reporter.send_report(prog=-1, msg="从 MinIO 获取文件时出错：%s" % str(e).replace("'", ""))
        raise

    try:
        # 使用 chunker 对文件进行切片处理
        layout_recognizer = parser_config.get("layout_recognize", "DeepDOC")
        if layout_recognizer == 'true' or layout_recognizer == 'false':
            layout_recognizer = bool(layout_recognizer)
        if isinstance(layout_recognizer, bool):
            layout_recognizer = "DeepDOC" if layout_recognizer else "Plain Text"
        parser_config['layout_recognize'] = layout_recognizer
        if parser_id.lower() in [ParserType.TABLE.value]:
            to_page = 100000
        async with chunk_limiter:
            cks = await trio.to_thread.run_sync(
                lambda: chunker.chunk(
                    filename=name, binary=binary, from_page=from_page,
                    to_page=to_page, lang=language, callback=reporter.call_reporter,
                    kb_id=kb_id, parser_config=parser_config, tenant_id=tenant_id
                ))
        # 日志输出：切片处理耗时
        task_logger.info(
            "文件切片处理耗时({}秒)：{}/{}".format(timer() - st, location, name)
        )

    except Exception as e:
        # 处理切片时出现错误，记录日志并更新进度
        task_logger.exception("切片处理时出错")
        # reporter.send_report(prog=-1, msg="服务器内部错误：切片处理时出错：%s" % str(e).replace("'", ""))
        if "OCR" in reporter.status.current_step:
            questions = "GPU内存不足,请稍后重试或优先执行非PDF和非图片文件\n如果多次尝试仍资源不足，建议关闭布局识别重试"
        else:
            chat_mdl = LLMBundle(tenant_id, llm_type, llm_name=llm_id, lang=language)
            questions = runtime_exception_extraction(chat_mdl, str(e), 1)
        reporter.send_report(prog=-1, msg=questions)
        task_logger.error(
            "切片处理失败：{}/{}，错误：{}".format(location, name, str(e))
        )
        raise e

    docs = []
    doc = {
        "doc_id": doc_id,
        "kb_id": [str(kb_id)]
    }
    if one_task.get("pagerank", ''):
        doc[PAGERANK_FLD] = int(one_task["pagerank"])
    el = 0
    # 遍历所有切片，构建最终文档
    wm = "model=Knowledge; run=2025-09-02; owner=ChainLink"
    for ck in cks:
        d = copy.deepcopy(doc)
        # 文字隐藏水印：均匀分布 5 份
        ck["content_with_weight"] = watermark.embed_watermark(ck["content_with_weight"], wm, every_n=12, copies=5,
                                                              mode="uniform")
        d.update(ck)
        d["id"] = xxhash.xxh64((ck["content_with_weight"] + str(d["doc_id"])).encode("utf-8")).hexdigest()
        d["create_time"] = str(datetime.now()).replace("T", " ")[:19]
        d["create_timestamp_flt"] = datetime.now().timestamp()
        if not d.get("image"):
            _ = d.pop("image", None)
            d["img_id"] = ""
            docs.append(d)
            continue

        try:
            # 将图片保存到 MinIO
            output_buffer = BytesIO()
            file_format = "jpeg"
            if isinstance(d["image"], bytes):
                output_buffer = BytesIO(d["image"])
            else:
                d["image"].save(output_buffer, format='JPEG')

            st = timer()
            img = requests_server.upload_file(output_buffer.getvalue(), f"{d['id']}.{file_format}")
            d['img_id'] = img['id']
            d['img_url'] = img['fileUrl']
            el += timer() - st  # 累加上传时间
        except Exception as e:
            task_logger.error("图片上传失败：%s" % str(e))
        # 设置图片 ID，并删除图片数据
        del d["image"]
        docs.append(d)

    # 日志输出：MinIO 上传耗时
    task_logger.info("MinIO 上传文件耗时({}秒)：{}".format(el, name))

    # 自动关键词和自动问题提取
    if parser_config.get("auto_keywords", 0):
        st = timer()
        reporter.send_report(msg="开始为每一个chunk生成关键词 ...")
        # chat_mdl = LLMService.query_model(tenant_id=tenant_id, llm_name=llm_id, llm_type=llm_type)
        chat_mdl = LLMBundle(tenant_id, llm_type, llm_name=llm_id, lang=language)

        async def doc_keyword_extraction(chat_mdl, d, topn):
            cached = get_llm_cache(chat_mdl.llm_name, d["content_with_weight"], "keywords", {"topn": topn})
            if not cached:
                async with chat_limiter:
                    cached = await trio.to_thread.run_sync(
                        lambda: keyword_extraction(chat_mdl, d["content_with_weight"], topn))
                set_llm_cache(chat_mdl.llm_name, d["content_with_weight"], cached, "keywords", {"topn": topn})
            if cached:
                d["important_kwd"] = cached.split(",")
                d["important_tks"] = rag_tokenizer.tokenize(" ".join(d["important_kwd"]))
            return

        async with trio.open_nursery() as nursery:
            for i in range(len(docs)):
                reporter.update_step(f"关键词生成中,共{len(docs)}个文件块,已生成{i}")
                nursery.start_soon(lambda: doc_keyword_extraction(chat_mdl, docs[i], parser_config["auto_keywords"]))
        reporter.send_report(msg="关键词生成耗时 {:.2f}s".format(timer() - st))

    if parser_config.get("auto_questions", 0):
        st = timer()
        reporter.send_report(msg="开始为每个chunk生成问答对 ...")
        chat_mdl = LLMBundle(tenant_id, llm_type, llm_name=llm_id, lang=language)

        async def doc_question_proposal(chat_mdl, d, topn):
            cached = get_llm_cache(chat_mdl.llm_name, d["content_with_weight"], "question", {"topn": topn})
            if not cached:
                async with chat_limiter:
                    cached = await trio.to_thread.run_sync(
                        lambda: question_proposal(chat_mdl, d["content_with_weight"], topn))
                set_llm_cache(chat_mdl.llm_name, d["content_with_weight"], cached, "question", {"topn": topn})
            if cached:
                d["question_kwd"] = cached.split("\n")
                d["question_tks"] = rag_tokenizer.tokenize("\n".join(d["question_kwd"]))

        async with trio.open_nursery() as nursery:
            for i in range(len(docs)):
                reporter.update_step(f"问答对生成中,共{len(docs)}个文件块,已生成{i}")
                nursery.start_soon(lambda: doc_question_proposal(chat_mdl, docs[i], parser_config["auto_questions"]))
        reporter.send_report(msg="问答生成耗时 {:.2f}s".format(timer() - st))

    if parser_config.get("tag_kb_ids", []):
        reporter.send_report(msg="开始为每个chunk生成标签 ...")
        kb_ids = list(map(str, parser_config["tag_kb_ids"]))
        topn_tags = parser_config.get("topn_tags", 3)
        S = 1000
        st = timer()
        examples = []
        all_tags = get_tags_from_cache(kb_ids)
        if not all_tags:
            all_tags = settings.retrievaler.all_tags_in_portion(kb_id, kb_ids, S)
            set_tags_to_cache(kb_ids, all_tags)
        else:
            all_tags = json.loads(all_tags)

        chat_mdl = LLMBundle(tenant_id, llm_type, llm_name=llm_id, lang=language)

        docs_to_tag = []
        for d in docs:
            if settings.retrievaler.tag_content(kb_id, kb_ids, d, all_tags, topn_tags=topn_tags, S=S):
                examples.append({"content": d["content_with_weight"], TAG_FLD: d[TAG_FLD]})
            else:
                docs_to_tag.append(d)

        async def doc_content_tagging(chat_mdl, d, topn_tags):
            cached = get_llm_cache(chat_mdl.llm_name, d["content_with_weight"], all_tags, {"topn": topn_tags})
            if not cached:
                picked_examples = random.choices(examples, k=2) if len(examples) > 2 else examples
                if not picked_examples:
                    picked_examples.append({"content": "This is an example", TAG_FLD: {'example': 1}})
                async with chat_limiter:
                    cached = await trio.to_thread.run_sync(
                        lambda: content_tagging(chat_mdl, d["content_with_weight"], all_tags, picked_examples,
                                                topn=topn_tags))
                if cached:
                    cached = json.dumps(cached)
            if cached:
                set_llm_cache(chat_mdl.llm_name, d["content_with_weight"], cached, all_tags, {"topn": topn_tags})
                d[TAG_FLD] = json.loads(cached)

        async with trio.open_nursery() as nursery:
            for i in range(len(docs_to_tag)):
                reporter.update_step(f"标签生成中,共{len(docs_to_tag)}组文档标签,已生成{i}")
                nursery.start_soon(lambda: doc_content_tagging(chat_mdl, docs_to_tag[i], topn_tags))
        reporter.send_report(msg="为{}个chunks生成标签完成，耗时 {:.2f}s".format(len(docs), timer() - st))

    return docs


def get_most_important(words: list, topn: int):
    filtered_words = [word for word in words if len(word) >= 2]
    if len(filtered_words) > topn:
        return filtered_words[:topn]
    return filtered_words


# def init_kb(row, vector_size: int):
#     """
#     初始化知识库，建es数据索引,使用知识库ID作为索引ID
#     :param row:
#     :return:
#     """
#     idxnm = search.index_name(row["kb_id"])
#     if ELASTICSEARCH.indexExist(idxnm):
#         return
#     return ELASTICSEARCH.createIdx(idxnm, json.load(
#         open(os.path.join(get_project_base_directory(), "conf", "mapping.json"), "r")))

def init_kb(row, vector_size: int):
    idxnm = search.index_name(row["kb_id"])
    return settings.docStoreConn.createIdx(idxnm, row.get("kb_id", ""), vector_size)


async def embedding(docs, mdl, parser_config=None, callback=None):
    if parser_config is None:
        parser_config = {}
    batch_size = 16
    tts, cnts = [], []
    for d in docs:
        tts.append(d.get("docnm_kwd", "Title"))
        c = "\n".join(d.get("question_kwd", []))
        if not c:
            c = d["content_with_weight"]
        c = re.sub(r"</?(table|td|caption|tr|th)( [^<>]{0,12})?>", " ", c)
        if not c:
            c = "None"
        cnts.append(c)

    tk_count = 0
    if len(tts) == len(cnts):
        vts, c = await trio.to_thread.run_sync(lambda: mdl.encode(tts[0: 1]))
        tts = np.concatenate([vts for _ in range(len(tts))], axis=0)
        tk_count += c

    cnts_ = np.array([])
    for i in range(0, len(cnts), batch_size):
        vts, c = await trio.to_thread.run_sync(
            lambda: mdl.encode([truncate(c, mdl.max_length - 10) for c in cnts[i: i + batch_size]]))
        if len(cnts_) == 0:
            cnts_ = vts
        else:
            cnts_ = np.concatenate((cnts_, vts), axis=0)
        tk_count += c
        callback(prog=0.7 + 0.2 * (i + 1) / len(cnts), msg="")
    cnts = cnts_

    title_w = float(parser_config.get("filename_embd_weight", 0.1))
    vects = (title_w * tts + (1 - title_w) *
             cnts) if len(tts) == len(cnts) else cnts

    assert len(vects) == len(docs)
    vector_size = 0
    for i, d in enumerate(docs):
        v = vects[i].tolist()
        vector_size = len(v)
        d["q_%d_vec" % len(v)] = v
    return tk_count, vector_size


async def run_raptor(row, chat_mdl, embd_mdl, vector_size, callback=None):
    chunks = []
    vctr_nm = "q_%d_vec" % vector_size
    for d in settings.retrievaler.chunk_list(row["doc_id"], row["kb_id"], [str(row["kb_id"])],
                                             fields=["content_with_weight", vctr_nm]):
        chunks.append((d["content_with_weight"], np.array(d[vctr_nm])))
    parser_config = json.loads(row['parser_config'])
    raptor = Raptor(
        parser_config["raptor"].get("max_cluster", 64),
        chat_mdl,
        embd_mdl,
        parser_config["raptor"]["prompt"],
        parser_config["raptor"]["max_token"],
        parser_config["raptor"]["threshold"]
    )
    original_length = len(chunks)
    chunks = await raptor(chunks, parser_config["raptor"]["random_seed"], callback)
    doc = {
        "doc_id": row["doc_id"],
        "kb_id": [str(row["kb_id"])],
        "docnm_kwd": row["name"],
        "title_tks": rag_tokenizer.tokenize(row["name"])
    }
    if row.get('pagerank', None):
        doc[PAGERANK_FLD] = int(row["pagerank"])
    res = []
    tk_count = 0
    for content, vctr in chunks[original_length:]:
        d = copy.deepcopy(doc)
        d["id"] = xxhash.xxh64((content + str(d["doc_id"])).encode("utf-8")).hexdigest()
        d["create_time"] = str(datetime.now()).replace("T", " ")[:19]
        d["create_timestamp_flt"] = datetime.now().timestamp()
        d[vctr_nm] = vctr.tolist()
        d["content_with_weight"] = content
        d["content_ltks"] = rag_tokenizer.tokenize(content)
        d["content_sm_ltks"] = rag_tokenizer.fine_grained_tokenize(d["content_ltks"])
        res.append(d)
        tk_count += num_tokens_from_string(content)
    return res, tk_count


def check_and_return_if_cancelled(task_id):
    """
    定时回调任务状态,如果解析过程中任务被取消,则截断任务并清除索引
    :param task_id:
    :return: 取消为true
    """
    status = requests_server.get_task_situation(task_id)
    if status:
        task_logger.info(f"任务 {task_id} 已经被取消.")
        return True
    return False


def get_time_gap(start, end=None):
    """
    获取时间差
    :param start: 开始时间
    :param end: 结束时间,不传的话默认当前时间
    :return:
    """
    if end:
        return "{:.2f}".format(end - start)
    return "{:.2f}".format(timer() - start)


async def do_handle_task(one_task):
    """
    :param one_task: 任务信息
    :return:
    """

    task_id = one_task['task_id']
    fid = one_task['fid']
    embd_id = one_task['embd_id']
    kb_id = one_task['kb_id']
    name = one_task['name']
    parser_config = json.loads(one_task['parser_config'])
    parser_id = one_task['parser_id']
    language = one_task['language']
    tenant_id = one_task['tenant_id']
    llm_type = "chat"
    global llm_name_or_id
    llm_id = llm_name_or_id

    lower_case_doc_engine = settings.DOC_ENGINE.lower()
    if lower_case_doc_engine == 'infinity' and parser_id.lower() == 'table':
        error_message = "Infinity不支持表解析方法，请使用其他解析方法或使用Elasticsearch作为文档引擎。"
        reporter.send_report(prog=-1, msg=error_message)
        raise Exception(error_message)

    if check_and_return_if_cancelled(task_id):
        raise TaskCancelException("任务已经手动取消")

    try:
        # bind embedding model
        model_config = {
            "llm_factory": fid,
            "api_key": "",
            "llm_name": embd_id,
            "api_base": ""
        }
        embedding_model = LLMBundle(one_task['tenant_id'], LLMType.EMBEDDING.value, model_config["llm_name"])
        vts, _ = embedding_model.encode(["ok"])
        vector_size = len(vts[0])
        embd_mdl = embedding_model.mdl
        task_logger.info(f"嵌入模型数据: {embd_mdl.__str__()}")
    except Exception as e:
        task_logger.exception(f"获取嵌入模型失败:{fid},{embd_id}")
        reporter.send_report(prog=-1, msg=str(e))
        return

    init_kb(one_task, vector_size)

    # Either using RAPTOR or Standard chunking methods
    if one_task.get("task_type", "") == "raptor":
        raptor = parser_config.get("raptor", {})
        if not raptor.get("use_raptor", False):
            graphrag_conf = parser_config.get("graphrag", {})
            if not graphrag_conf.get("use_graphrag", False):
                return
            one_task['task_type'] = 'graphrag'
            await do_handle_task(one_task)
            return
        # bind LLM for raptor
        chat_model = LLMBundle(tenant_id, llm_type, llm_name=llm_id, lang=language)
        # run RAPTOR
        chunks, token_count = await run_raptor(one_task, chat_model, embedding_model, vector_size,
                                               reporter.call_reporter)
    # Either using graphrag or Standard chunking methods
    elif one_task.get("task_type", "") == "graphrag":
        # global task_limiter
        # task_limiter = trio.CapacityLimiter(2)
        graphrag_conf = parser_config.get("graphrag", {})
        start_ts = timer()
        chat_model = LLMBundle(tenant_id, llm_type, llm_name=llm_id, lang=language)
        with_resolution = graphrag_conf.get("resolution", False)
        with_community = graphrag_conf.get("community", False)
        await run_graphrag(one_task, language, with_resolution, with_community, chat_model, embedding_model,
                           reporter.call_reporter)
        settings.docStoreConn.refresh_index(search.index_name(kb_id))
        return
    else:
        # Standard chunking methods
        start_ts = timer()
        chunks = await build_chunks(one_task)
        task_logger.info("文件{}分块耗时 : {:.2f}s".format(name, timer() - start_ts))
        if chunks is None:
            return
        if not chunks:
            reporter.send_report(prog=1., msg=f" 文件{name}未生成chunk")
            return

        reporter.send_report(msg="生成{}个chunks".format(len(chunks)))
        start_ts = timer()
        try:
            token_count, vector_size = await embedding(chunks, embedding_model, parser_config, reporter.call_reporter)
        except Exception as e:
            error_message = "嵌入模型出错:{}".format(str(e))
            reporter.send_report(prog=-1, msg=error_message)
            task_logger.exception(error_message)
            token_count = 0
            raise
        progress_message = "嵌入chunk成功，耗时 ({:.2f}s)".format(timer() - start_ts)
        task_logger.info(progress_message)
        reporter.send_report(msg=progress_message)

    chunk_count = len(set([chunk["id"] for chunk in chunks]))
    es_bulk_size = 4
    st = timer()
    for b in range(0, len(chunks), es_bulk_size):
        doc_store_result = await trio.to_thread.run_sync(
            lambda: settings.docStoreConn.insert(documents=chunks[b:b + es_bulk_size],
                                                 indexName=search.index_name(kb_id),
                                                 knowledgebaseId=kb_id))
        if b % 128 == 0:
            reporter.send_report(prog=0.8 + 0.1 * (b + 1) / len(chunks), msg="")
        if doc_store_result:
            error_message = f"插入文档块错误，请检查日志并同时检查ES状态！！{doc_store_result}"
            reporter.send_report(prog=-1, msg=error_message,
                                 chunk_count=chunk_count, tk_count=token_count)
            raise Exception(error_message)
    settings.docStoreConn.refresh_index(search.index_name(kb_id))
    reporter.token_count += token_count
    reporter.chunk_count += chunk_count
    reporter.send_report(msg=f"插入文档块完成，耗时{get_time_gap(start=st)}",
                         chunk_count=reporter.chunk_count, tk_count=reporter.token_count)
    if one_task.get("task_type", "") == "raptor":
        one_task['task_type'] = 'raptor'
        await do_handle_task(one_task)
    else:
        one_task['task_type'] = 'graphrag'
        await do_handle_task(one_task)


# 是否存在正在执行的任务
has_executing_task = False


# 修改 start_executor_thread 函数结构
async def handle_task():
    global has_executing_task
    try:
        if has_executing_task:
            return
        else:
            pid = os.getpid()
            task_logger.info(f"进程{pid}空闲,等待接收新任务...")
        try:
            # 获取未开始的任务，提交新任务
            tasks = requests_server.get_un_start_task(1)
            if not tasks:
                return
            task = tasks[0]
            task['task_id'] = str(task['task_id'])
            task['doc_id'] = str(task['doc_id'])
            task['kb_id'] = str(task['kb_id'])

            # 初始化任务并确认接收任务
            reporter.fill_new_task_meta_data(doc_id=task['doc_id'], kb_id=task['kb_id'], task_id=task['task_id'],
                                             from_page=task['from_page'], to_page=task['to_page'])
            requests_server.confirm_task_accept(task['task_id'])
            task_logger.info(f"已接受任务{task['task_id']},文件:{task['name']}")
            has_executing_task = True
            task_logger.info("开始解析任务{}".format(json.dumps(task)))
            reporter.send_report(msg="任务开始.")
            task_logger.info(f"开始解析任务{task}")
            await do_handle_task(task)
            reporter.send_report(prog=1, msg="任务结束.")

        except TaskCancelException:
            reporter.send_report(prog=-1, msg="手动取消任务,中断解析")
        except Exception as e:
            try:
                reporter.send_report(prog=-1, msg="解析失败,请检查日志")
            except Exception as e1:
                task_logger.info(
                    f"============================= 任务回调失败，请检查java程序 ============================== {str(e1)}")
            task_logger.exception("任务解析失败{},{}".format(json.dumps(task), str(e)))
        finally:
            has_executing_task = False
            reporter.clear_task_meta_data()
        torch.cuda.empty_cache()  # 显式释放显存
        await trio.sleep(15)
    except Exception as e:
        task_logger.exception(f"获取执行任务列表失败:{str(e)}")
        await trio.sleep(15)


reporter = TaskReporter(report_interval=60)
llm_name_or_id = None


async def main():
    padding = "*" * 25
    device_ids = os.getenv('CUDA_VISIBLE_DEVICES', '0')
    task_logger.info(f"{padding} CUDA_VISIBLE_DEVICES:{device_ids} {padding} ")
    settings.init_settings()
    models = requests_server.get_model_by_id(1)
    if models is None:
        task_logger.exception(f"{padding} llm模型启动错误,没有查询到相应的模型 {padding} ")
    else:
        chat_models = [model for model in models if 'chat' in model.get('model_type', '').split(',')]
        if len(chat_models) == 0:
            task_logger.exception(f"{padding} llm模型启动错误,没有查询到相应的模型 {padding} ")
        else:
            available_models = None
            try:
                llm_model = get_base_config("llm_model")
                default_model = llm_model["default_model"]
                available_models = [model for model in chat_models if
                                    model.get('llm_id') == default_model]
            except Exception as e:
                task_logger.info(f"没有设置默认模型:{str(e)}")
            if not available_models:
                available_models = [model for model in chat_models if
                                    model.get('api_key') is None or model.get('api_key') == '']
            if not available_models:
                available_models = [model for model in chat_models if
                                    model.get('api_key') is None or model.get('api_key') == '']
            global llm_name_or_id
            llm_name_or_id = available_models[0]['llm_id']
            task_logger.info(f"{padding} llm模型启动成功,调用的语言模型为:{llm_name_or_id} {padding} ")

            task_logger.info(r"""
              ______           __      ______                     __
             /_  __/___ ______/ /__   / ____/  _____  _______  __/ /_____  _____
              / / / __ `/ ___/ //_/  / __/ | |/_/ _ \/ ___/ / / / __/ __ \/ ___/
             / / / /_/ (__  ) ,<    / /____>  </  __/ /__/ /_/ / /_/ /_/ / /
            /_/  \__,_/____/_/|_|  /_____/_/|_|\___/\___/\__,_/\__/\____/_/
                """)
            with reporter.task_context():
                async with trio.open_nursery() as nursery:
                    while True:
                        async with task_limiter:
                            nursery.start_soon(handle_task)
                            await trio.sleep(10)


if __name__ == "__main__":
    faulthandler.enable()
    trio.run(main)
