import base64
import hashlib
import hmac
import json
from typing import Dict, Any, List

import requests

from rag.jyj.session_manager import ApiAuthor


def generate_signature(base64_data: str, secret_key: str) -> str:
    """生成HMAC-SHA256签名"""
    signature = hmac.new(
        secret_key.encode('utf-8'),
        base64_data.encode('utf-8'),
        hashlib.sha256
    ).digest()
    return f"HmacSHA256.{base64.b64encode(signature).decode('utf-8')}"


def build_header(header_dic: Dict[str, Any]) -> Dict[str, str]:
    """
    构建请求头

    参数:
    header_dic (dict): 包含以下字段:
        - company (str): 公司名称
        - product (str): 知识库产品名称
        - productId (str): 知识库注册在管理平台的产品ID
        - operateType (int): 知识库操作类型 0-知识库管理 1-知识库业务
        - operate (int): 操作内容：0-新增datasets 1-修改datasets 2-删除datasets 3-查询datasets
                          4-新增文档 5-修改文档 6-删除文档 7-查询/使用文档 8-已向量化数据导入
        - datasets (list): 本次操作涉及的知识库（数据集/文档集）
            - id (str): 知识库（数据集/文档集）的uuid
            - secretLevel (int): 密级：0-公开/非密 1-内部 2-秘密 3-机密 4-绝密
            - name (str): 知识库（数据集/文档集）名称
        - documents (list): 本次操作涉及的文档
            - id (str): 文档的uuid
            - secretLevel (int): 密级：0-公开/非密 1-内部 2-秘密 3-机密 4-绝密
            - name (str): 文档名称
            - datasetId (str): 文档所属知识库（数据集/文档集）的uuid

    返回:
    dict: 请求头字典
    """
    # 转换为Base64编码字符串
    json_str = json.dumps(header_dic, ensure_ascii=False, separators=(',', ':'))
    m_gateway_kb = base64.b64encode(json_str.encode('utf-8')).decode('utf-8')

    # 注意：这里使用了硬编码的密钥"12312"，您可能需要从配置或环境变量中获取
    return {
        "M-Gateway-KB": m_gateway_kb,
        "M-Gateway-KB-DIGEST": generate_signature(m_gateway_kb, "12312"),
        "Content-Type": "application/json"
    }


class KBPolicyClient:
    def __init__(self, base_url: str, company: str, product: str, product_id: str,
                 verify_ssl: bool = False):
        """
        初始化知识库策略客户端

        参数:
        base_url (str): 基础URL，格式如 "https://ip:port"
        company (str): 公司名称
        product (str): 知识库产品名称
        product_id (str): 知识库注册在管理平台的产品ID
        secret_key (str): 用于生成签名的密钥，默认为"12312"
        verify_ssl (bool): 是否验证SSL证书，默认为False不验证
        """
        self.base_url = base_url.rstrip('/')
        self.company = company
        self.product = product
        self.product_id = product_id
        self.verify_ssl = verify_ssl

    def _make_request(self, method: str, header_dic: Dict[str, Any],
                      user_id, **kwargs) -> Dict[str, Any]:
        """
        发送HTTP请求的通用方法

        参数:
        method (str): HTTP方法 ('GET', 'PUT', 'POST', 'DELETE')
        header_dic (dict): 用于构建请求头的字典
        **kwargs: 其他requests参数
        返回:
        Dict[str, Any]: 响应数据
        """

        print(f"知识库策略请求参数:{json.dumps(kwargs.get('json'))}")
        # 每次请求单独计算header
        from rag.jyj import kb_monitor_app_id, kb_monitor_secret_key, base_url
        api_author = ApiAuthor(
            appId=kb_monitor_app_id,
            secret_key=kb_monitor_secret_key,
            base_url=base_url
        )

        # 生成认证头
        auth_headers = api_author.generate_auth_request_headers(user_id)
        headers = build_header(header_dic)
        headers.update(auth_headers)

        # 确保headers包含JSON内容类型
        headers.setdefault('Content-Type', 'application/json')

        try:
            # 使用json参数，requests会自动序列化并设置正确的Content-Type[1,5](@ref)
            from rag.jyj import kb_api_url
            response = requests.request(
                method=method,
                url=kb_api_url,
                headers=headers,
                verify=self.verify_ssl,
                **kwargs
            )

            # 如果响应内容不为空，解析为JSON
            if response.text:
                return response.json()
            else:
                return {
                    "code": response.status_code,
                    "message": "Empty response",
                    "data": None
                }

        except requests.exceptions.RequestException as e:
            return {
                "code": -1,
                "message": f"Request failed: {str(e)}",
                "data": None
            }
        except json.JSONDecodeError as e:
            return {
                "code": -2,
                "message": f"JSON decode error: {str(e)}",
                "data": None
            }

    def replace_kb_policy(self, user_id, request_data: Dict[str, Any], datasets: list) -> Dict[str, Any]:
        """
        知识库策略覆盖 - 替换全部知识库策略
        请求方式: PUT

        参数:
        request_data (dict): 请求参数，包含以下字段:
            - datasets (list): 知识库（数据集/文档集）列表
                - id (str): 知识库（数据集/文档集）的uuid
                - secretLevel (int): 密级：0-公开/非密 1-内部 2-秘密 3-机密 4-绝密
                - name (str, optional): 知识库（数据集/文档集）名称
                - users (list): 知识库（数据集/文档集）授权可访问的用户列表
                    - id (str): 用户Id
                    - name (str, optional): 用户名称
                    - secretLevel (int): 用户密级：0-非密 1-内部 2-一般 3-重要 4-核心

        返回:
        dict: 接口返回数据
        """
        # 构建header字典
        header_dic = {
            "company": self.company,
            "product": self.product,
            "productId": self.product_id,
            "operateType": 0,  # 知识库管理
            "operate": 0,  # 修改datasets
            "datasets": datasets,
            "documents": []  # 此操作不涉及文档
        }

        # 添加productId到请求数据
        request_data_with_id = request_data.copy()
        request_data_with_id["productId"] = self.product_id

        return self._make_request(
            method='PUT',
            header_dic=header_dic,
            user_id=user_id,
            json=request_data_with_id
        )

    def update_kb_policy(self, user_id, request_data: Dict[str, Any], datasets: list) -> Dict[str, Any]:
        """
        知识库策略更新 - 更新已有知识库策略
        请求方式: POST

        参数:
        request_data (dict): 请求参数，包含以下字段:
            - datasets (list): 知识库（数据集/文档集）列表
                - id (str): 知识库（数据集/文档集）的uuid
                - secretLevel (int): 密级：0-公开/非密 1-内部 2-秘密 3-机密 4-绝密
                - name (str, optional): 知识库（数据集/文档集）名称
                - users (list): 知识库（数据集/文档集）授权可访问的用户列表
                    - id (str): 用户Id
                    - name (str, optional): 用户名称
                    - secretLevel (int): 用户密级：0-非密 1-内部 2-一般 3-重要 4-核心

        返回:
        dict: 接口返回数据
        """
        # 构建header字典
        header_dic = {
            "company": self.company,
            "product": self.product,
            "productId": self.product_id,
            "operateType": 0,  # 知识库管理
            "operate": 1,  # 修改datasets
            "datasets": datasets,
            "documents": []  # 此操作不涉及文档
        }

        # 添加productId到请求数据
        request_data_with_id = request_data.copy()
        request_data_with_id["productId"] = self.product_id

        return self._make_request(
            method='POST',
            header_dic=header_dic,
            json=request_data_with_id,
            user_id=user_id
        )

    def delete_kb_policy(self, user_id, datasets: List[dict]) -> Dict[str, Any]:
        """
        知识库策略删除 - 删除对应知识库策略
        请求方式: DELETE

        参数:
        ids (list): 知识库（数据集/文档集）的uuid列表

        返回:
        dict: 接口返回数据
        """

        # 构建header字典
        header_dic = {
            "company": self.company,
            "product": self.product,
            "productId": self.product_id,
            "operateType": 0,  # 知识库管理
            "operate": 2,  # 删除datasets
            "datasets": datasets,
            "documents": []  # 此操作不涉及文档
        }

        ids = [dataset["id"] for dataset in datasets]

        # 构建请求数据
        request_data = {
            "productId": self.product_id,
            "ids": ids
        }

        return self._make_request(
            method='DELETE',
            header_dic=header_dic,
            json=request_data,
            user_id=user_id
        )

    def query_kb_policy(self, datasets: list, kb_id, user_id,
                        start_page: int = 1, limit: int = 10) -> Dict[str, Any]:
        """
        知识库策略查询 - 查询知识库策略
        请求方式: GET

        参数:
        dataset_id (str, optional): 知识库（数据集/文档集）的Id
        start_page (int): 分页起始页码，默认为1
        limit (int): 分页每页行数，默认为10

        返回:
        dict: 接口返回数据
        """
        # 构建header字典
        header_dic = {
            "company": self.company,
            "product": self.product,
            "productId": self.product_id,
            "operateType": 0,  # 知识库管理
            "operate": 3,  # 查询datasets
            "datasets": datasets if datasets else [],
            "documents": []  # 此操作不涉及文档
        }

        # 构建查询参数
        params = {
            "productId": self.product_id,
            "datasetId": kb_id,
            "startPage": start_page,
            "limit": limit
        }

        return self._make_request(
            method='GET',
            header_dic=header_dic,
            params=params,
            user_id=user_id
        )


#
kb_id = "1998659697695080450"
test_name = "123123"

# 使用示例
if __name__ == "__main__":
    from rag.jyj import sys_userId, kb_api_url
    from rag.jyj import kb_policy_client

    # 1. 策略覆盖示例
    replace_data = {
        "datasets": [
            {
                "id": kb_id,
                "secretLevel": 0,
                "name": test_name,
                "users": [
                    {
                        "id": sys_userId,
                        "name": "",
                        "secretLevel": 0
                    }
                ]
            }
        ]
    }

    datasets = [{"id": kb_id, "secretLevel": 0, "name": test_name}]

    # replace_result = kb_policy_client.replace_kb_policy(sys_userId, replace_data, datasets=datasets)
    # print("策略覆盖结果:", replace_result)

    # 2. 策略更新示例
    update_data = {
        "datasets": [
            {
                "id": kb_id,
                "secretLevel": 0,
                "name": "12345",
                "users": [
                    {
                        "id": sys_userId,
                        "name": "",
                        "secretLevel": 1
                    }
                ]
            }
        ]
    }
    # datasets = [{"id": kb_id, "secretLevel": 0, "name": test_name}]
    # update_result = kb_policy_client.update_kb_policy(sys_userId, update_data, datasets)
    # print("策略更新结果:", update_result)

    # 2. 策略更新示例
    # update_data = {
    #     "datasets": [
    #         {
    #             "id": "54321",
    #             "secretLevel": 0,
    #             "name": "54321",
    #             "users": [
    #                 {
    #                     "id": sys_userId,
    #                     "name": "",
    #                     "secretLevel": 0
    #                 }
    #             ]
    #         }
    #     ]
    # }
    # datasets = [{"id": kb_id, "secretLevel": 0, "name": test_name}]
    # update_result = kb_policy_client.update_kb_policy(sys_userId, update_data, datasets)
    # print("策略更新结果:", update_result)


    # 3. 策略查询示例
    datasets = []
    query_result = kb_policy_client.query_kb_policy(
        datasets=datasets,  # 可选
        kb_id="",
        user_id=sys_userId,
        start_page=1,
        limit=10
    )
    print("策略查询结果:", query_result)

    # 4. 策略删除示例
    datasets = [{"id": "1998656591246737409", "secretLevel": 0, "name": test_name},
                {"id": "1998658983191199746", "secretLevel": 0, "name": test_name}]
    delete_result = kb_policy_client.delete_kb_policy(sys_userId, datasets)
    print("策略删除结果:", delete_result)
