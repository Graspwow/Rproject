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
from rag.settings import logging

from flask import request, jsonify

from api.db.services.dialog_service import runtime_ocr_typesetting
from api.db.services.llm_service import LLMBundle
from api.utils import get_base_config
from api.utils.api_utils import get_json_result, build_error_result
from api.utils.api_utils import validate_request
from rag.app import picture, naive
from rag.svr import requests_server
from rag.utils.storage_factory import STORAGE_IMPL
from check_license import license_required


def print_process(**kwargs):
    pass


@manager.route('/image2text', methods=['POST'])
@validate_request("bucket", "name")
@license_required
def image2text():
    req = request.json
    bucket = req["bucket"]
    name = req["name"]
    binary = STORAGE_IMPL.get(bucket, name)
    if name.endswith(".pdf"):
        chunk = naive.chunk(filename=name, binary=binary, from_page=0, tenant_id=1, callback=print_process,
                            lang="Chinese")
        text = [c['content_with_weight'] for c in chunk]
        return get_json_result(data=text)
    chunk = picture.chunk(filename=name, binary=binary, tenant_id=1, callback=print_process, lang="Chinese")
    text = [c['content_with_weight'].split('\n') for c in chunk]
    return get_json_result(data=text)


@manager.route('/image2text_v2', methods=['POST'])
@validate_request()
@license_required
def image2text_v2():
    # 检查请求中是否包含文件
    if 'file' not in request.files:
        return jsonify({"error": "No file part in the request"}), 400

    # 获取文件对象
    file = request.files['file']

    # 检查文件是否为空
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400

    # 读取文件内容
    filename = file.filename
    file_content = file.read()  # 读取文件的二进制内容

    # 如果文件是 PDF 格式，调用 PDF 处理逻辑
    if filename.endswith(".pdf"):
        chunk = naive.chunk(filename=filename, binary=file_content, from_page=0, to_page=1, tenant_id=1,
                            callback=print_process,
                            lang="Chinese")
        text = [c['content_with_weight'].split('\n') for c in chunk]
        return jsonify(data=text)
    else:
        return build_error_result()


@manager.route('/image2text_v3', methods=['POST'])
@validate_request()
@license_required
def image2text_v3():
    # 检查请求中是否包含文件
    if 'file' not in request.files:
        return jsonify({"error": "No file part in the request"}), 400

    # 获取文件对象
    file = request.files['file']

    # 检查文件是否为空
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400

    # 读取文件内容
    file_content = file.read()  # 读取文件的二进制内容
    result = picture.ocr_process(binary=file_content)
    return get_json_result(data=result)


@manager.route('/image2text_v4', methods=['POST'])
@validate_request()
@license_required
def image2text_v4():
    # 检查请求中是否包含文件
    if 'file' not in request.files:
        return jsonify({"error": "No file part in the request"}), 400

    # 获取文件对象
    file = request.files['file']

    # 检查文件是否为空
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400

    logging.info("请求进入")
    # 读取文件内容
    file_content = file.read()  # 读取文件的二进制内容
    result = picture.ocr_process(binary=file_content)
    logging.info("ocr执行成功")
    text = typesetting(result)
    logging.info("大模型执行成功")
    res = {"result": result, "typesetting": text}
    return get_json_result(data=res)


def typesetting(result):
    try:
        models = requests_server.get_model_by_id(1)
        if models:
            chat_models = [model for model in models if 'chat' in model.get('model_type', '').split(',')]
            if len(chat_models) > 0:
                available_models = None
                try:
                    llm_model = get_base_config("llm_model")
                    default_model = llm_model["default_model"]
                    available_models = [model for model in chat_models if
                                        model.get('llm_id') == default_model]
                except Exception as e:
                    print(f"没有设置默认模型:{str(e)}")
                if not available_models:
                    available_models = [model for model in chat_models if
                                        model.get('api_key') is None or model.get('api_key') == '']
                if not available_models:
                    available_models = [model for model in chat_models if
                                        model.get('api_key') is None or model.get('api_key') == '']
                llm_name_or_id = available_models[0]['llm_id']
                chat_mdl = LLMBundle(1, "chat", llm_name=llm_name_or_id, lang="Chinese")
                json_string = json.dumps(result, ensure_ascii=False)
                return runtime_ocr_typesetting(chat_mdl, json_string)
    except Exception as e:
        print(f"排版发生了错误{str(e)}")
        return result
