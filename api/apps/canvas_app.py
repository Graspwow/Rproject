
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
import logging

from flask import request, Response

from agent.canvas_manager import canvas_manager
from api.db.services.dialog_service import LLMService
from api.utils import get_uuid
from api.utils.api_utils import get_json_result, server_error_response, validate_request
from check_license import license_required
from rag.monitoring import validate_canvas_run_io
from rag.svr.requests_server import get_canvas_dsl, update_conversion_dsl


@manager.route('/completion', methods=['POST'])
@license_required
def run():
    req = request.json
    stream = req.get("stream", True)
    dsl = req

    if not isinstance(dsl, str):
        dsl = json.dumps(dsl, ensure_ascii=False)

    # 初始化用户模型
    if not req.get("tenant_id"):
        raise ValueError("参数异常")
    LLMService.pull_models(req.get("tenant_id"))

    final_ans = {"reference": [], "content": ""}
    message_id = req.get("message_id", get_uuid())
    canvas_id = req.get("id", get_uuid())
    try:
        canvas = canvas_manager.get_canvas(canvas_id, dsl, req["tenant_id"])
        canvas.update_access_time()
        if "message" in req and req["message"] != "":
            canvas.messages.append({"role": "user", "content": req["message"], "id": message_id})
            canvas.add_user_input(req["message"])
        elif "messages" in req and len(req["messages"]) > 0:
            canvas.add_user_input(req["messages"][-1]["content"])
    except Exception as e:
        return server_error_response(e)

    if stream:
        def sse():
            nonlocal answer, dsl
            try:
                for ans in canvas.run(stream=True):
                    if ans.get("running_status"):
                        yield "data:" + json.dumps({"code": 200, "msg": "",
                                                    "data": {"answer": ans["content"],
                                                             "running_status": True}},
                                                   ensure_ascii=False) + "\n\n"
                        continue
                    for k in ans.keys():
                        final_ans[k] =ans[k]
                    ans = {"answer": ans["content"], "reference": ans.get("reference", [])}
                    yield "data:" + json.dumps({"code": 200, "msg": "", "data": ans}, ensure_ascii=False) + "\n\n"

                canvas.messages.append({"role": "assistant", "content": final_ans["content"], "id": message_id})
                canvas.history.append(("assistant", final_ans["content"]))
                if final_ans.get("reference"):
                    canvas.reference.append(final_ans["reference"])
                if not canvas.get_stop_generation():
                    dsl = json.loads(str(canvas))
                yield "data:" + json.dumps({"code": 200, "msg": "",
                                            "data": {"answer": {"dsl": dsl}, "reference": []}}, ensure_ascii=False) + "\n\n"
            except Exception as e:
                yield "data:" + json.dumps({"code": 500, "msg": str(e),
                                            "data": {"answer": "**ERROR**: " + str(e), "reference": []}},
                                           ensure_ascii=False) + "\n\n"
            yield "data:" + json.dumps({"code": 200, "msg": "", "data": True, "msgId": message_id}, ensure_ascii=False) + "\n\n"

        resp = Response(sse(), mimetype="text/event-stream")
        resp.headers.add_header("Cache-control", "no-cache")
        resp.headers.add_header("Connection", "keep-alive")
        resp.headers.add_header("X-Accel-Buffering", "no")
        resp.headers.add_header("Content-Type", "text/event-stream; charset=utf-8")
        return resp

    for answer in canvas.run(stream=False):
        if answer.get("running_status"):
            continue
        final_ans["content"] = "\n".join(answer["content"]) if "content" in answer else ""
        canvas.messages.append({"role": "assistant", "content": final_ans["content"], "id": message_id})
        if final_ans.get("reference"):
            canvas.reference.append(final_ans["reference"])
        dsl = json.loads(str(canvas))
        return get_json_result(data={"answer": final_ans["content"], "reference": final_ans.get("reference", []), "msgId": message_id}), dsl


@manager.route('/stop', methods=['POST'])
@license_required
def stop_generation():
    """停止当前正在进行的生成过程"""
    req = request.json

    try:
        # 从请求中获取对话ID或其他标识符
        canvas_id = req.get("id")
        if not canvas_id:
            raise ValueError("id 不能为空")
            # 从 Canvas 管理器获取 Canvas 实例
        canvas = canvas_manager.get_canvas(canvas_id)
        if not canvas:
            return server_error_response("当前会话没有在运行")
        canvas.stop_generation()
        canvas.update_access_time()
        return get_json_result(data="已经停止生成了")
    except Exception as e:
        return server_error_response(e)


@manager.route('/input_elements', methods=['POST'])
@validate_request("component_id")
@license_required
def input_elements():
    req = request.json
    cpn_id = req.get("component_id")
    dsl = req

    if not isinstance(dsl, str):
        dsl = json.dumps(dsl, ensure_ascii=False)

    # 初始化用户模型
    if not req.get("tenant_id"):
        raise ValueError("参数异常")
    LLMService.pull_models(req.get("tenant_id"))

    canvas_id = req.get("id", get_uuid())
    try:
        canvas = canvas_manager.get_canvas(canvas_id, dsl, req["tenant_id"])

        return get_json_result(data=canvas.get_component_input_elements(cpn_id))
    except Exception as e:
        return server_error_response(e)


@manager.route('/debug', methods=['POST'])
@validate_request("id", "component_id", "params")
@license_required
def debug():
    req = request.json
    try:
        for p in req["params"]:
            assert "key" in p, "不存在key值"
        
        canvas = canvas_manager.get_canvas(req['id'])
        canvas.get_component(req["component_id"])["obj"]._param.debug_inputs = req.get("params")
        df = canvas.get_component(req["component_id"])["obj"].debug()
        return get_json_result(data=df.to_dict(orient="records"))
    except Exception as e:
        return server_error_response(e)


""" ================================ 运行接口画布逻辑隐藏 ================================="""
@manager.route('/run', methods=['POST'])
@validate_request("conversation_id", "app_id", "user_id")
@license_required
@validate_canvas_run_io()
def run_canvas():
    req = request.json

    stream = req.get("stream", True)
    conversation_id = req.get("conversation_id")
    app_id = req.get("app_id")
    user_id = req.get("user_id")
    jyj_unique = req.get("jyj_unique", user_id)
    params = req.get('params', [])
    is_cache = req.get("is_cache", False)
    is_not_first = req.get("is_not_first", True)
    is_clear_history = req.get("is_clear_history", False)
    canvas_id = conversation_id + "_" + app_id + "_" + user_id

    # 始终从 get_canvas_dsl 获取最新DSL数据
    dsl_response = get_canvas_dsl(conversation_id, app_id, user_id)
    raw_dsl = json.loads(dsl_response.get("canvas_content", {}))
    canvas = canvas_manager.get_canvas(canvas_id)

    if (canvas and len(canvas.path) > 0 and len(canvas.get_component(canvas.path[-1][-1])["downstream"]) == 0):
        is_clear_history = True

    if is_clear_history:
        if hasattr(canvas, "messages"):
            canvas.messages.clear()
        if hasattr(canvas, "history"):
            canvas.history.clear()

    if canvas and len(canvas.path) > 0 and len(canvas.get_component(canvas.path[-1][-1])["downstream"]) > 0 and is_not_first:
        raw_dsl["path"] = canvas.path

    if hasattr(canvas, "history"):
        raw_dsl["history"] = canvas.history

    if hasattr(canvas, "messages"):
        raw_dsl["messages"] = canvas.messages

    # 统一转换为字符串格式
    if isinstance(raw_dsl, dict):
        dsl = json.dumps(raw_dsl, ensure_ascii=False)
    elif not isinstance(raw_dsl, str):
        dsl = str(raw_dsl)
    else:
        dsl = raw_dsl

    logging.info(f"应用id: {app_id}, 用户id: {user_id}, 会话id: {conversation_id}, 问题: {req.get('message', '')}")
    # 初始化用户模型
    if not req.get("user_id"):
        raise ValueError("参数异常")
    LLMService.pull_models(req.get("user_id"))

    final_ans = {"reference": [], "content": ""}
    message_id = get_uuid()

    try:
        canvas = canvas_manager.get_canvas(canvas_id, dsl, req["user_id"])
        canvas.update_access_time()

        ## 设置传递进来的begin参数
        if len(params) != 0:
            for p in params:
                paramKey = p["key"]
                if "value" not in p:
                    continue
                paramValue = p["value"]
                for bp in canvas.get_component("Begin")["obj"]._param.query:
                    if bp["key"] != paramKey:
                        continue
                    bp["value"] = paramValue

        if "message" in req and req.get('message', '') != "":
            canvas.messages.append({"role": "user", "content": req.get('message', ''), "id": message_id})
            canvas.add_user_input(req.get('message', ''))
    except Exception as e:
        return server_error_response(e)

    if stream:
        def sse():
            nonlocal answer, dsl
            try:
                for ans in canvas.run(stream=True, app_id=app_id, conversation_id=conversation_id, user_id=jyj_unique):
                    if ans.get("running_status"):
                        yield "data:" + json.dumps({"code": 200, "msg": "",
                                                    "data": {"answer": ans["content"],
                                                             "running_status": True}},
                                                   ensure_ascii=False) + "\n\n"
                        continue
                    for k in ans.keys():
                        final_ans[k] =ans[k]
                    ans = {"answer": ans["content"], "reference": ans.get("reference", [])}
                    yield "data:" + json.dumps({"code": 200, "msg": "", "data": ans}, ensure_ascii=False) + "\n\n"

                canvas.messages.append({"role": "assistant", "content": final_ans["content"], "id": message_id})
                canvas.history.append(("assistant", final_ans["content"]))
                if final_ans.get("reference"):
                    reference = final_ans["reference"]
                    reference["id"] = message_id
                    canvas.reference.append(reference)
                if not canvas.get_stop_generation():
                    dsl = str(canvas)
                    # 调用java接口保存dsl
                    if is_cache:
                        if dsl_response.get("name", "") == "":
                            messages = canvas.messages
                            for param in messages:
                                if param.get("role") == "user" and (param.get("content") != "" or param.get("content") is not None):
                                    name = param.get("content")[:20]
                                    update_conversion_dsl(str(canvas), conversation_id, app_id, user_id, name)
                        else:
                            update_conversion_dsl(str(canvas), conversation_id, app_id, user_id, None)

                    if canvas and len(canvas.path) > 0 and len(canvas.get_component(canvas.path[-1][-1])["downstream"]) > 0:
                        canvas_manager.get_canvas(canvas_id, dsl, req["user_id"])
            except Exception as e:
                logging.error("报错的DSL: %s", dsl)
                logging.error("Error: %s", e)
                yield "data:" + json.dumps({"code": 500, "msg": str(e),
                                            "data": {"answer": "**ERROR**: " + str(e), "reference": []}},
                                           ensure_ascii=False) + "\n\n"
                canvas.path.pop()
            yield "data:" + json.dumps({"code": 200, "msg": "", "data": True, "msgId": message_id}, ensure_ascii=False) + "\n\n"

        resp = Response(sse(), mimetype="text/event-stream")
        resp.headers.add_header("Cache-control", "no-cache")
        resp.headers.add_header("Connection", "keep-alive")
        resp.headers.add_header("X-Accel-Buffering", "no")
        resp.headers.add_header("Content-Type", "text/event-stream; charset=utf-8")
        return resp

    for answer in canvas.run(stream=False, app_id=app_id, conversation_id=conversation_id, user_id=jyj_unique):
        if answer.get("running_status"): continue
        final_ans["content"] = "\n".join(answer["content"]) if "content" in answer else ""
        canvas.messages.append({"role": "assistant", "content": final_ans["content"], "id": message_id})
        if final_ans.get("reference"):
            canvas.reference.append(final_ans["reference"])
        dsl = str(canvas)
        if canvas and len(canvas.path) > 0 and len(canvas.get_component(canvas.path[-1][-1])["downstream"]) > 0:
            canvas_manager.get_canvas(canvas_id, dsl, req["user_id"])
        if is_cache:
            if dsl_response.get("name", "") == "":
                messages = canvas.messages
                for param in messages:
                    if param.get("role") == "user" and (param.get("content") != "" or param.get("content") is not None):
                        name = param.get("content")[:20]
                        update_conversion_dsl(str(canvas), conversation_id, app_id, user_id, name)
            else:
                update_conversion_dsl(str(canvas), conversation_id, app_id, user_id, None)
        return get_json_result(data={"answer": final_ans["content"], "reference": final_ans.get("reference", []), "msgId": message_id})

@manager.route('/clearHistory', methods=['POST'])
@validate_request("conversation_id", "app_id", "user_id")
def clearHistory():
    req = request.json
    conversation_id = req.get("conversation_id")
    app_id = req.get("app_id")
    user_id = req.get("user_id")

    canvas_id = conversation_id + "_" + app_id + "_" + user_id
    canvas = canvas_manager.get_canvas(canvas_id)

    if canvas is not None:
        if hasattr(canvas, "messages"):
            canvas.messages.clear()
        if hasattr(canvas, "history"):
            canvas.history.clear()

        dsl = str(canvas)
        canvas_manager.get_canvas(canvas_id, dsl, req["user_id"])

    return get_json_result(data=True)


@manager.route('/getParams', methods=['POST'])
@validate_request("conversation_id", "app_id", "user_id")
def getParams():
    req = request.json

    conversation_id = req.get("conversation_id")
    app_id = req.get("app_id")
    user_id = req.get("user_id")
    canvas_id = conversation_id + "_" + app_id + "_" + user_id
    # 始终从 get_canvas_dsl 获取最新DSL数据
    dsl_response = get_canvas_dsl(conversation_id, app_id, user_id)
    raw_dsl = json.loads(dsl_response.get("canvas_content", {}))
    canvas = canvas_manager.get_canvas(canvas_id)

    # 统一转换为字符串格式
    if isinstance(raw_dsl, dict):
        dsl = json.dumps(raw_dsl, ensure_ascii=False)
    elif not isinstance(raw_dsl, str):
        dsl = str(raw_dsl)
    else:
        dsl = raw_dsl

    try:
        if canvas is None:
            canvas = canvas_manager.get_canvas(canvas_id, dsl, user_id)

        return get_json_result(data=canvas.get_component_input_elements("Begin"))
    except Exception as e:
        return server_error_response(e)
