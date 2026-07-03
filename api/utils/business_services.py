import json

import requests
from api.settings import BUSINESS_HOST


QUERY_MODEL_PREFIX = "/api/queryLLM"
QUERY_KONWLEDGE_PREFIX = "/api/queryKnowledgeByIds"

def get_model_by_id(tenant_id, business_host=BUSINESS_HOST):
    if business_host.endswith('/'):
        business_host = business_host.rstrip('/')
    path = f"{business_host}{QUERY_MODEL_PREFIX}"

    try:
        response = requests.get(path, json={"tenant_id": tenant_id})
    except requests.exceptions.RequestException as e:
        # 处理请求异常
        print(f"Request failed: {e}")
        raise Exception("Request Business Service Failed!")
    return handle_request_result(response)

def get_knowledge_by_ids(ids, business_host=BUSINESS_HOST):
    if business_host.endswith('/'):
        business_host = business_host.rstrip('/')

    path = f"{business_host}{QUERY_MODEL_PREFIX}"
    try:
        response = requests.post(path, json={"ids": ids})
    except requests.exceptions.RequestException as e:
        # 处理请求异常
        print(f"Request failed: {e}")
        raise Exception("Request Business Service Failed!")
    return handle_request_result(response)

def handle_request_result(response):
    content = response.content.decode('utf-8')
    if isinstance(content, str):
        content = json.loads(content)
    if content.get("code") != '200':
        print(f"Request failed: {content.get('msg')}")
        raise Exception(content.get("msg"))
    return content.get("data")


if __name__ == '__main__':
    response = requests.get("http://135.31.66.66:8088/rag/api/queryLLM", {"tenant_id": "1"})
    data = handle_request_result(response)
    print(data)