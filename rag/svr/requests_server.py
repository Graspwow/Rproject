import json

import requests

from api.db import TaskStatus
from api.utils import get_base_config, validate_url
from rag.settings import task_logger, logging

## java服务相关配置
res = get_base_config("java_server")
logging.info(f"java_server config: {res}")
java_domain = validate_url("domain", res)
# 确保java_domain包含协议前缀
if not java_domain.startswith(('http://', 'https://')):
    java_domain = 'http://' + java_domain
logging.info(f"java_domain: {java_domain}")

## 解析器相关配置
paser = validate_url("paser", res)
callback = validate_url("callback", paser)
urls = validate_url("requests", callback)
task_url = validate_url("task_url", urls)
process_url = validate_url("task_process_url", urls)
task_detail_url = validate_url("task_detail_url", urls)
task_confirm_url = validate_url("task_confirm_url", urls)
# 模型相关配置
dialog = validate_url("dialog", res)
model_url = validate_url("model_url", dialog)
knowledge_url = validate_url("knowledge_url", dialog)
query_dsl_url = validate_url("query_dsl_url", dialog)
update_dsl_url = validate_url("update_dsl_url", dialog)

file_conf = validate_url("file_conf", res)
upload_url = validate_url("upload_url", file_conf)

# 公文相关配置
official_doc = validate_url("official_doc", res)
doc_info_url = validate_url("doc_info_url", official_doc)
plan_url = validate_url("plan_url", official_doc)



def get_un_start_task(count=1):
    """
    从java获取未执行的任务列表
    :param count:  获取的任务数量
    :return:
    """
    url = java_domain + task_url
    data = {'count': count}

    response = requests.post(url, data=data)
    if response.status_code == 200:
        # 尝试将返回的JSON数据解析为字典
        response_dict = response.json()
        return response_dict['data']
    else:
        task_logger.error("获取执行任务列表失败{}".format(response.status_code))
    # 捕获所有请求相关的异常
    return None


def get_task_situation(task_id):
    """
    获取任务的状态,主要用于取消执行任务时中断解析任务
    :param task_id: 任务ID
    :return: 任务运行状态
    """
    url = java_domain + task_detail_url
    data = {'taskId': task_id}
    # 发送POST请求
    response = requests.post(url, data=data)
    if response.status_code == 200:
        response_dict = response.json()
        if 'data' in response_dict:
            if response_dict['data'] is None:
                return False
        if 'data' in response_dict and 'run' in response_dict['data']:
            return response_dict['data']['run'] == TaskStatus.CANCEL
        else:
            task_logger.error("响应格式错误，缺少必要的键")
    else:
        task_logger.error(" 获取任务状态失败，状态码: {}".format(response.status_code))
    return False


def report_task_process(process):
    """
    回调解析进度
    :param process: 进度详情
    :return:
    """
    url = java_domain + process_url
    try:
        response = requests.post(url, json=process)
        if response.status_code == 200:
            try:
                response_dict = response.json()
                return response_dict['data']
            except ValueError as e:
                task_logger.error("回调解析进度失败,解析JSON数据失败: {}".format(str(e)))
        else:
            task_logger.error(" 回调解析进度失败，状态码: {}".format(response.status_code))
    except requests.RequestException as e:
        # 捕获所有请求相关的异常
        task_logger.error("回调解析进度失败: {}".format(str(e)))
    return False


def confirm_task_accept(task_id):
    """
    确认接收任务
    :param task_id: 任务ID
    :return: 任务运行状态
    """
    url = java_domain + task_confirm_url
    data = {'taskId': task_id}
    # 发送POST请求
    response = requests.post(url, data=data)
    if response.status_code == 200:
        response_dict = response.json()
        if 'data' in response_dict:
            return response_dict['data']
        else:
            task_logger.error("响应格式错误，缺少必要的键")
    else:
        task_logger.error(" 确认接收任务失败，状态码: {}".format(response.status_code))
    return False


def get_model_by_id(tenant_id):
    if tenant_id is None or tenant_id == '':
        return []

    url = java_domain + model_url
    try:
        response = requests.get(url, params={"tenant_id": tenant_id})
        logging.info(f"模型数据: {response.text}")
    except requests.exceptions.RequestException as e:
        # 处理请求异常
        logging.error(f"Request failed: {e}")
        raise Exception("Request Business Service Failed!")
    return handle_request_result(response)


def get_knowledge_by_ids(ids):
    if not isinstance(ids, list):
        ids = ids.split(",")

    if len(ids) == 0:
        return []

    url = java_domain + knowledge_url

    try:
        response = requests.post(url, json=ids, headers={"Content-Type": "application/json"})
        logging.info(f"知识库数据: {response.text}")
    except requests.exceptions.RequestException as e:
        # 处理请求异常
        logging.error(f"Request failed: {e}")
        raise Exception("Request Business Service Failed!")
    return handle_request_result(response)


def get_canvas_dsl(conversation_id, app_id, tenant_id):
    url = java_domain + query_dsl_url
    logging.info(f"Requesting URL: {url}")
    logging.info(f"java_domain: {java_domain}, query_dsl_url: {query_dsl_url}")

    try:
        response = requests.get(url, params={"conversation_id": conversation_id, "app_id": app_id, "user_id": tenant_id})
        dsl = handle_request_result(response)
    except requests.exceptions.RequestException as e:
        # 处理请求异常
        logging.error(f"Request failed: {e}")
        raise Exception("Request Business Service Failed!")
    return dsl



def update_conversion_dsl(dsl_data: str, conversation_id: str, app_id: str, user_id: str, name):
    data = {
        "conversation_id": conversation_id,
        "app_id": app_id,
        "canvas_content": dsl_data,
        "user_id": user_id,
        "name": name
    }
    url = java_domain + update_dsl_url
    try:
        response = requests.post(url, json=data)
        logging.info(f"更新DSL结果: {response.text}")
    except requests.exceptions.RequestException as e:
        # 处理请求异常
        logging.error(f"Request failed: {e}")
        raise Exception("Request Business Service Failed!")
    return handle_request_result(response)

def upload_file(file_byte: bytes, file_name: str):

    url = java_domain + upload_url
    # 创建表单数据
    data = {
    }

    files = {
        "file": (file_name, file_byte)  # 使用元组指定文件名和文件内容
    }
    try:
        response = requests.post(url, data=data, files=files)
        logging.info(f"文件上传结果: {response.text}")
    except requests.exceptions.RequestException as e:
        # 处理请求异常
        logging.error(f"Request failed: {e}")
        raise Exception("Request Business Service Failed!")
    return handle_request_result(response)
    

def handle_request_result(response):
    content = response.content.decode('utf-8')
    if isinstance(content, str):
        content = json.loads(content)
    if content.get("code") != '200':
        logging.error(f"Request failed: {content.get('msg')}")
        raise Exception(f'业务服务{content.get("msg")}')
    return content.get("data")

def get_doc_by_id(doc_id):
    """
    根据文档id获取文档信息
    """
    data = {
        "id":doc_id
    }
    url = java_domain + doc_info_url
    try:
        response = requests.post(url, json=data)
        logging.info(f"公文解析数据: {response.text}")
    except Exception as e:
        logging.error(f"Request failed: {e}")
        raise Exception("Request Business Service Failed!")
    return handle_request_result(response)

    
def get_plan_by_id(id):
    url = java_domain + plan_url +f"?id={id}"
    try:
        response = requests.get(url)
        #logging.info(f"公文校对数据: {response.text}")
    except Exception as e:
        logging.error(f"Request failed: {e}")
        raise Exception("Request Business Service Failed!")
    return handle_request_result(response)



if __name__ == '__main__':
    res = get_base_config("java")
    print()
