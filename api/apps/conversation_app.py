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
import json
import traceback
from copy import deepcopy
from flask import request, Response

from api.entity import *
from api.db import LLMType
from api.db.services.dialog_service import chat, LLMService
from api.utils.api_utils import get_json_result, validate_request
from api.utils.api_utils import server_error_response, get_data_error_result
from check_license import license_required
from rag.monitoring import validate_canvas_run_io

@manager.route('/completion', methods=['POST'])
@license_required
@validate_canvas_run_io()
def completion_run():
    req = request.json
    ## 数据初始化
    conv = ConversationModel(req)
    # 初始化用户模型
    if not req.get("tenant_id"):
        raise ValueError("参数异常")
    LLMService.pull_models(req.get("tenant_id"))

    # 对话消息初始化
    msg = []
    req["messages"]
    for m in req["messages"]:
        if m["role"] == "system":
            continue
        if m["role"] == "assistant" and not msg:
            continue
        msg.append(m)
    del req["messages"]
    message_id = msg[-1].get("id")

    # 判断对话是否存在
    if not conv.dialog:
        raise get_data_error_result(msg="Dialog not found!")
    dia = conv.dialog
    del req["dialog"]

    try:
        # 预先生成消息返回格式和引用信息
        conv.add_message(context="", message_id=message_id, role="")
        conv.add_reference(chunks=[], doc_aggs=[])

        def fillin_conv(ans):
            """
            填充对话信息的答案
            参数:
                ans: 答案
            """
            nonlocal conv, message_id
            if not conv.reference:
                conv.reference.append(ans["reference"])
            else:
                conv.reference[-1] = ans["reference"]
            conv.messages[-1] = {"role": "assistant", "content": ans["answer"],
                                "id": message_id, "prompt": ans.get("prompt", "")}
            ans["id"] = message_id

        def stream():
            nonlocal dia, msg, req, req
            try:
                for ans in chat(dia, msg, True, **req):
                    fillin_conv(ans)
                    yield "data:" + json.dumps({"code": 200, "msg": "", "data": ans}, ensure_ascii=False) + "\n\n"
            except Exception as e:
                traceback.print_exc()
                yield "data:" + json.dumps({"code": 500, "msg": str(e),
                                            "data": {"answer": "**ERROR**: " + str(e), "reference": []}},
                                           ensure_ascii=False) + "\n\n"
            yield "data:" + json.dumps({"code": 200, "msg": "", "data": True}, ensure_ascii=False) + "\n\n"

        if req.get("stream", True):
            resp = Response(stream(), mimetype="text/event-stream")
            resp.headers.add_header("Cache-control", "no-cache")
            resp.headers.add_header("Connection", "keep-alive")
            resp.headers.add_header("X-Accel-Buffering", "no")
            resp.headers.add_header("Content-Type", "text/event-stream; charset=utf-8")
            return resp
        else:
            answer = None
            for ans in chat(dia, msg, **req):
                answer = ans
                fillin_conv(ans)
                break
            return get_json_result(data=answer)

    except Exception as e:
        return server_error_response(e)


@manager.route('/run', methods=['POST'])
@license_required
@validate_request("conversation_id", "app_id", "user_id")
def run():
    req = request.json
    stream = req.get("stream", True)

    # 获取必要参数
    conversation_id = req.get("conversation_id")
    app_id = req.get("app_id")
    user_id = req.get("user_id")

    # 处理messages字段 - 如果是字符串，转换为消息格式
    if "messages" in req and isinstance(req["messages"], str):
        from api.utils import get_uuid
        message_id = get_uuid()
        # 将字符串消息转换为标准消息格式
        user_message = {
            "role": "user",
            "content": req["messages"],
            "id": message_id
        }
        req["messages"] = [user_message]

    # 获取对话配置 - 支持对话类型和画布类型
    from rag.svr.requests_server import get_canvas_dsl
    import json

    try:
        dsl_response = get_canvas_dsl(conversation_id, app_id, user_id)
        logging.info(f"dsl_response：{dsl_response}")

        # 优先检查是否有conversation.dialog（对话类型）- 数据格式更标准
        if dsl_response.get("conversation") and dsl_response["conversation"].get("dialog"):
            logging.info("进入对话类型分支")
            logging.info("进入对话类型分支")
            conversation_data = dsl_response["conversation"]
            dialog_data = conversation_data["dialog"]

            # 构造dialog配置 - 注意Java返回的是驼峰命名，需要平铺结构
            dialog_config = {
                "llm_id": dialog_data.get("llmId") or dialog_data.get("llm_id"),  # 兼容驼峰和下划线命名
                "llm_type": dialog_data.get("llmType") or dialog_data.get("llm_type"),
                "kb_ids": dialog_data.get("kbIds") or dialog_data.get("kb_ids", ""),
                "prompt_config": dialog_data.get("promptConfig") or dialog_data.get("prompt_config"),
                "top_n": dialog_data.get("topN") or dialog_data.get("top_n", 6),
                "top_k": dialog_data.get("topK") or dialog_data.get("top_k", 1024),
                "similarity_threshold": dialog_data.get("similarityThreshold") or dialog_data.get("similarity_threshold", 0.2),
                "vector_similarity_weight": dialog_data.get("vectorSimilarityWeight") or dialog_data.get("vector_similarity_weight", 0.3),
                "llm_setting": dialog_data.get("llmSetting") or dialog_data.get("llm_setting"),
                "do_refer": dialog_data.get("doRefer") or dialog_data.get("do_refer", 0)
            }
            req["dialog"] = dialog_config

            # 同时设置tenant_id到req顶层
            req["tenant_id"] = conversation_data.get("tenant_id", user_id)
        # 检查是否有canvas_content（画布类型）
        elif dsl_response.get("canvas_content"):
            logging.info("进入画布类型分支")
            canvas_data = json.loads(dsl_response.get("canvas_content", "{}"))
            # 如果canvas_content中有嵌套的dialog，提取出来
            if "dialog" in canvas_data:
                req["dialog"] = canvas_data["dialog"]
                req["tenant_id"] = canvas_data.get("tenant_id", user_id)
            else:
                # 如果canvas_content本身就是dialog配置
                req["dialog"] = canvas_data
                req["tenant_id"] = user_id
        else:
            # 如果都没有，使用默认配置
            req["dialog"] = {}

    except Exception as e:
        # 如果获取配置失败，使用默认配置
        req["dialog"] = {}

    # 打印实际的req内容用于调试
    logging.info(f"req内容：{req}")
    logging.info(f"req['dialog']：{req.get('dialog', 'NOT_FOUND')}")

    # 数据初始化
    conv = ConversationModel(req)

    # 初始化用户模型 - 参考 canvas_app.py 的做法，使用 user_id 作为 tenant_id
    if not req.get("user_id"):
        raise ValueError("参数异常")
    LLMService.pull_models(req.get("user_id"))

    # 对话消息初始化
    msg = []
    if req.get("messages"):
        for m in req["messages"]:
            if m["role"] == "system":
                continue
            if m["role"] == "assistant" and not msg:
                continue
            msg.append(m)
        del req["messages"]

    if not msg:
        raise ValueError("没有有效的消息内容")

    message_id = msg[-1].get("id")
    if not message_id:
        from api.utils import get_uuid
        message_id = get_uuid()
        msg[-1]["id"] = message_id

    # 判断对话是否存在
    if not conv.dialog:
        return get_data_error_result(msg="Dialog not found!")
    dia = conv.dialog

    # 确保req中包含tenant_id参数
    if "tenant_id" not in req:
        req["tenant_id"] = req.get("user_id")  # 使用user_id作为tenant_id

    if "dialog" in req:
        del req["dialog"]

    try:
        # 预先生成消息返回格式和引用信息
        conv.add_message(context="", message_id=message_id, role="")
        conv.add_reference(chunks=[], doc_aggs=[])

        def fillin_conv(ans):
            """
            填充对话信息的答案
            参数:
                ans: 答案
            """
            nonlocal conv, message_id
            if not conv.reference:
                conv.reference.append(ans["reference"])
            else:
                conv.reference[-1] = ans["reference"]
            conv.messages[-1] = {"role": "assistant", "content": ans["answer"],
                                "id": message_id, "prompt": ans.get("prompt", "")}
            ans["id"] = message_id

        def stream_response():
            nonlocal dia, msg, req
            try:
                for ans in chat(dia, msg, True, **req):
                    fillin_conv(ans)
                    yield "data:" + json.dumps({"code": 200, "msg": "", "data": ans}, ensure_ascii=False) + "\n\n"
            except Exception as e:
                traceback.print_exc()
                yield "data:" + json.dumps({"code": 500, "msg": str(e),
                                            "data": {"answer": "**ERROR**: " + str(e), "reference": []}},
                                           ensure_ascii=False) + "\n\n"
            yield "data:" + json.dumps({"code": 200, "msg": "", "data": True}, ensure_ascii=False) + "\n\n"

        if stream:
            resp = Response(stream_response(), mimetype="text/event-stream")
            resp.headers.add_header("Cache-control", "no-cache")
            resp.headers.add_header("Connection", "keep-alive")
            resp.headers.add_header("X-Accel-Buffering", "no")
            resp.headers.add_header("Content-Type", "text/event-stream; charset=utf-8")
            return resp
        else:
            answer = None
            for ans in chat(dia, msg, False, **req):
                answer = ans
                fillin_conv(ans)
                break
            return get_json_result(data=answer)

    except Exception as e:
        return server_error_response(e)