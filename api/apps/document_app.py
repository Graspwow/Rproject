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
import os
import re

from elasticsearch_dsl import Q
from flask import request

from api.db.services.file_service import FileService
from api.settings import RetCode
from api.utils.api_utils import get_json_result, server_error_response
from api.utils.api_utils import validate_request
from api.utils.file_utils import get_project_base_directory
from api.utils.web_utils import is_valid_url
from deepdoc.parser.html_parser import RAGFlowHtmlParser
from rag.nlp import search
from check_license import license_required
# from rag.utils.es_conn import ELASTICSEARCH
from api import settings


@manager.route('/change_status', methods=['POST'])
@validate_request("doc_id", "status", "kb_id")
@license_required
def change_status():
    req = request.json
    if str(req["status"]) not in ["0", "1"]:
        return get_json_result(
            data=False,
            msg='"Status" must be either 0 or 1!',
            code=RetCode.ARGUMENT_ERROR)
    try:
        status = int(req["status"])
        kb_id = req["kb_id"]
        settings.docStoreConn.update({"doc_id": req["doc_id"]}, {"available_int": status},
                                     search.index_name(kb_id), kb_id)
        return get_json_result(data=True)
    except Exception as e:
        return server_error_response(e)


@manager.route('/rm', methods=['POST'])  # noqa: F821
@validate_request("doc_id")
@license_required
def rm():
    req = request.json
    doc_ids = req["doc_id"]
    kbId = req["kbId"]
    if isinstance(doc_ids, str):
        doc_ids = [doc_ids]
    errors = ""
    for doc_id in doc_ids:
        # 一定要进行类型转换，否则可能导致脚本错误
        doc_id = str(doc_id)
        try:
            settings.docStoreConn.delete({"doc_id": doc_id}, search.index_name(kbId), kbId)
            settings.docStoreConn.update({"kb_id": kbId,
                                          "knowledge_graph_kwd": ["entity", "relation", "graph", "subgraph",
                                                                  "community_report"], "source_id": doc_id},
                                         {"remove": {"source_id": doc_id}},
                                         search.index_name(kbId), kbId)
            settings.docStoreConn.update({"kb_id": kbId, "knowledge_graph_kwd": ["graph"]},
                                         {"removed_kwd": "Y"},
                                         search.index_name(kbId), kbId)
            settings.docStoreConn.delete({"kb_id": kbId,
                                          "knowledge_graph_kwd": ["entity", "relation", "graph", "subgraph",
                                                                  "community_report"],
                                          "must_not": {"exists": "source_id"}},
                                         search.index_name(kbId), kbId)
        except Exception as e:
            errors += str(e)

    if errors:
        return get_json_result(data=False, msg=errors, code=settings.RetCode.SERVER_ERROR)

    return get_json_result(data=True)


@manager.route('/rm_kb', methods=['post'])
@validate_request("kb_id")
def rm_kb():
    req = request.json
    kb_id = req["kb_id"]
    try:
        settings.docStoreConn.deleteIdx(indexName=search.index_name(kb_id))
    except Exception as e:
        print(f"删除Es索引失败{str(e)}")
    return get_json_result(data=True)


@manager.route('/parse', methods=['POST'])  # noqa: F821
@license_required
def parse():
    url = request.json.get("url") if request.json else ""
    if url:
        if not is_valid_url(url):
            return get_json_result(
                data=False, msg='The URL format is invalid', code=settings.RetCode.ARGUMENT_ERROR)
        download_path = os.path.join(get_project_base_directory(), "logs/downloads")
        os.makedirs(download_path, exist_ok=True)
        from seleniumwire.webdriver import Chrome, ChromeOptions
        options = ChromeOptions()
        options.add_argument('--headless')
        options.add_argument('--disable-gpu')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_experimental_option('prefs', {
            'download.default_directory': download_path,
            'download.prompt_for_download': False,
            'download.directory_upgrade': True,
            'safebrowsing.enabled': True
        })
        driver = Chrome(options=options)
        driver.get(url)
        res_headers = [r.response.headers for r in driver.requests if r and r.response]
        if len(res_headers) > 1:
            sections = RAGFlowHtmlParser().parser_txt(driver.page_source)
            driver.quit()
            return get_json_result(data="\n".join(sections))

        class File:
            filename: str
            filepath: str

            def __init__(self, filename, filepath):
                self.filename = filename
                self.filepath = filepath

            def read(self):
                with open(self.filepath, "rb") as f:
                    return f.read()

        r = re.search(r"filename=\"([^\"]+)\"", str(res_headers))
        if not r or not r.group(1):
            return get_json_result(
                data=False, msg="Can't not identify downloaded file", code=settings.RetCode.ARGUMENT_ERROR)
        f = File(r.group(1), os.path.join(download_path, r.group(1)))
        txt = FileService.parse_docs([f], "")
        return get_json_result(data=txt)

    if 'file' not in request.files:
        return get_json_result(
            data=False, msg='No file part!', code=settings.RetCode.ARGUMENT_ERROR)

    file_objs = request.files.getlist('file')
    txt = FileService.parse_docs(file_objs, "1")

    return get_json_result(data=txt)
