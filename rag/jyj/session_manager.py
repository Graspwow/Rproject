import base64
import hashlib
import hmac
import json
import urllib.parse
import uuid
from datetime import datetime
from typing import Optional, Dict

import jwt
import requests

from rag.utils.redis_conn import REDIS_CONN


class JsonParseException(Exception):
    """JSON解析异常"""
    pass


class ResponseException(Exception):
    """HTTP响应异常"""
    pass


class Signer:
    """签名工具类"""

    @staticmethod
    def hmac_sha256_base64(base64_data: str, secret_key: bytes) -> str:
        """使用HMAC-SHA256对Base64数据进行签名"""
        data = base64.b64decode(base64_data)
        hmac_sha256 = hmac.new(secret_key, data, hashlib.sha256)
        return base64.b64encode(hmac_sha256.digest()).decode('utf-8')

    @staticmethod
    def hmac_sha256(data: str, secret_key: bytes) -> str:
        """使用HMAC-SHA256对字符串数据进行签名"""
        hmac_sha256 = hmac.new(secret_key, data.encode('utf-8'), hashlib.sha256)
        return base64.b64encode(hmac_sha256.digest()).decode('utf-8')


class AbsJson:
    """JSON序列化基类"""

    def to_json_string(self) -> str:
        """将对象转换为JSON字符串"""
        return json.dumps(self, default=lambda o: o.__dict__,
                          ensure_ascii=False, separators=(',', ':'))


class Token(AbsJson):
    """令牌类"""

    def __init__(self):
        self.token: Optional[str] = None
        self.decoded_jwt: Optional[dict] = None
        self.token_info: Optional[TokenInfo] = None

    @classmethod
    def from_json(cls, json_str: str) -> 'Token':
        """从JSON字符串创建Token实例"""
        try:
            data = json.loads(json_str)
            instance = cls()
            instance.token = data.get('token')
            instance.decoded_jwt = data.get('decoded_jwt')

            # 处理token_info字段
            token_info_data = data.get('token_info')
            if token_info_data:
                instance.token_info = TokenInfo.get_instance(token_info_data)

            return instance
        except json.JSONDecodeError as e:
            raise JsonParseException(f"Failed to parse Token JSON: {str(e)}")
        except Exception as e:
            raise JsonParseException(f"Failed to create Token from JSON: {str(e)}")

    @classmethod
    def from_jwt(cls, token_str: str) -> 'Token':
        """从JWT字符串创建Token实例（保持原有逻辑）"""
        instance = cls()
        instance.token = token_str
        try:
            # 解码但不验证（因为可能没有密钥）
            instance.decoded_jwt = jwt.decode(token_str, options={"verify_signature": False})

            # 创建TokenInfo
            instance.token_info = TokenInfo.get_instance(instance.decoded_jwt)

        except Exception as e:
            raise JsonParseException(f"Failed to parse JWT token: {str(e)}")
        return instance

    def is_expired(self) -> bool:
        """检查令牌是否过期"""
        if not self.decoded_jwt or 'exp' not in self.decoded_jwt:
            return True
        exp_timestamp = self.decoded_jwt['exp']
        return datetime.now().timestamp() > exp_timestamp

    def get_expires_at(self) -> Optional[datetime]:
        """获取过期时间"""
        if not self.decoded_jwt or 'exp' not in self.decoded_jwt:
            return None
        return datetime.fromtimestamp(self.decoded_jwt['exp'])

    def get_token(self) -> Optional[str]:
        return self.token


class TokenInfo(AbsJson):
    """令牌信息"""

    def __init__(self, app_id: str = None, user_id: str = None):
        self.app_id = app_id
        self.user_id = user_id

    @classmethod
    def get_instance(cls, token_info_data) -> 'TokenInfo':
        """从数据创建TokenInfo实例"""
        if isinstance(token_info_data, bytes):
            token_info_data = token_info_data.decode('utf-8')

        if isinstance(token_info_data, str):
            # 如果是字符串，尝试解析为JSON
            data = json.loads(token_info_data)
        elif isinstance(token_info_data, dict):
            # 如果是字典，直接使用
            data = token_info_data
        else:
            # 其他类型，尝试转换为字典
            data = token_info_data

        instance = cls()
        instance.app_id = data.get('app_id')
        instance.user_id = data.get('user_id')
        return instance


class RequestId(AbsJson):
    """请求ID类"""

    def __init__(self):
        self.requestId: Optional[str] = None
        self.digest: Optional[str] = None

    @classmethod
    def generate(cls, secret_key: bytes) -> 'RequestId':
        """生成请求ID"""
        instance = cls()
        instance.requestId = str(uuid.uuid4())
        instance.digest = Signer.hmac_sha256(instance.requestId, secret_key)
        return instance

    @classmethod
    def from_json_body(cls, body: str) -> 'RequestId':
        """从JSON字符串创建实例"""
        data = json.loads(body)
        instance = cls()
        instance.requestId = data.get('requestId')
        instance.digest = data.get('digest')
        return instance

    @classmethod
    def from_base64_json_body(cls, base64_body: str) -> 'RequestId':
        """从Base64编码的JSON字符串创建实例"""
        body = base64.b64decode(base64_body).decode('utf-8')
        return cls.from_json_body(body)

    def verify(self, secret_key: bytes) -> bool:
        """验证签名"""
        if not self.requestId or not self.digest or not secret_key:
            return False

        expected_digest = Signer.hmac_sha256(self.requestId, secret_key)
        return self.digest == expected_digest


class OpenSessionRequest(AbsJson):
    """打开会话请求"""

    def __init__(self, appId: str = None, userId: str = None):
        self.appId = appId
        self.userId = userId
        self.requestId: Optional[str] = None
        self.digest: Optional[str] = None

        if appId and userId:
            self.requestId = str(uuid.uuid4())

    def get_signed_open_session_param_body(self, secret_key: bytes) -> str:
        """获取签名的请求体"""
        if not self.appId or not self.userId or not self.requestId:
            raise ValueError("Missing required fields for signing")

        data_to_sign = self.appId + self.userId + self.requestId
        self.digest = Signer.hmac_sha256(data_to_sign, secret_key)
        return self.to_json_string()


class CloseSessionRequest(AbsJson):
    """关闭会话请求"""

    def __init__(self, token: str = None):
        self.token = token
        self.requestId: Optional[str] = None
        self.digest: Optional[str] = None

        if token:
            self.requestId = str(uuid.uuid4())

    def get_signed_close_session_body(self, secret_key: bytes) -> str:
        """获取签名的请求体"""
        if not self.token or not self.requestId:
            raise ValueError("Missing required fields for signing")

        data_to_sign = self.token + self.requestId
        self.digest = Signer.hmac_sha256(data_to_sign, secret_key)
        return self.to_json_string()

    @classmethod
    def from_json(cls, json_str: str) -> 'CloseSessionRequest':
        """从JSON字符串创建实例"""
        data = json.loads(json_str)
        instance = cls()
        instance.token = data.get('token')
        instance.requestId = data.get('requestId')
        instance.digest = data.get('digest')
        return instance


class SessionResponse(AbsJson):
    """会话响应"""

    def __init__(self):
        self.code: Optional[int] = None
        self.message: Optional[str] = None
        self.data: Optional[Token] = None

    @classmethod
    def get_instance(cls, body: str) -> 'SessionResponse':
        """从响应体创建实例"""
        data = json.loads(body)
        instance = cls()
        instance.code = int(data.get('code'))
        instance.message = data.get('message')

        # 处理data字段
        data_field = data.get('data', {})
        if isinstance(data_field, dict) and 'token' in data_field:
            instance.data = Token.from_jwt(data_field['token'])
        elif isinstance(data_field, str):
            # 如果data是直接的token字符串
            instance.data = Token.from_jwt(data_field)

        return instance


class HttpClient:
    """HTTP客户端"""

    def __init__(self, timeout: int = 30):
        self.timeout = timeout
        self.session = requests.Session()

        # 配置SSL验证（不验证，与Java版本一致）
        self.session.verify = False
        # 禁用SSL警告
        import urllib3
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    def post(self, url: str, body: str, headers: Optional[dict] = None) -> str:
        """发送POST请求"""
        if headers is None:
            headers = {}

        headers.setdefault('Content-Type', 'application/json')

        try:
            response = self.session.post(
                url,
                data=body,
                headers=headers,
                timeout=self.timeout,
                verify=False
            )

            if response.status_code == 200:
                return response.text
            else:
                raise ResponseException(
                    f"{response.reason} {response.status_code} {response.text}"
                )

        except requests.RequestException as e:
            raise ResponseException(f"HTTP request failed: {str(e)}")


class ApiAuthor:
    """API认证主类 - 整合所有功能"""

    OPEN_SESSION_URL = "/session/createSession"
    CLOSE_SESSION_URL = "/session/destroySession"

    def __init__(self, appId: str, secret_key: str, base_url: str):
        """
        初始化API认证客户端

        Args:
            appId: 应用ID
            secret_key: 密钥
            base_url: 基础URL
        """
        if not all([appId, secret_key, base_url]):
            raise ValueError("All parameters (appId, userId, secret_key, base_url) are required")

        self.appId = appId
        self.secret_key = secret_key.encode('utf-8')
        self.base_url = base_url.rstrip('/')
        self.http_client = HttpClient()

        # 验证URL格式
        try:
            urllib.parse.urlparse(self.base_url)
        except Exception as e:
            raise ValueError(f"Invalid base URL: {str(e)}")

    def generate_auth_request_headers(self, user_id) -> Dict[str, str]:
        """
        生成认证请求头

        Returns:
            包含认证头的字典

        Raises:
            Exception: 当会话创建失败时抛出
        """
        # 如果当前令牌不存在或已过期，创建新会话
        current_token = self.get_token(user_id=user_id)
        if current_token is None:
            open_session_request = OpenSessionRequest(self.appId, user_id)
            signed_body = open_session_request.get_signed_open_session_param_body(self.secret_key)

            url = f"{self.base_url}{self.OPEN_SESSION_URL}"
            result = self.http_client.post(url, signed_body)

            response = SessionResponse.get_instance(result)
            if response.code != 0:
                raise Exception(f"Open session failed with code {response.code}, {response.message}")
            current_token = response.data
            self.cache_token(user_id=user_id, token=current_token, exp=1200)

        # 生成请求头
        headers = {}
        headers["M-Gateway-Token"] = current_token.get_token()

        requestId = RequestId.generate(self.secret_key)
        requestId_json = requestId.to_json_string()
        encoded_request = base64.b64encode(requestId_json.encode('utf-8')).decode('utf-8')
        headers["M-Gateway-Request"] = encoded_request

        return headers

    def close_current_token(self, user_id):
        """
        关闭当前令牌会话

        Raises:
            Exception: 当会话关闭失败时抛出
        """
        current_token = self.get_token(user_id=user_id)
        if current_token is None:
            return

        close_session_request = CloseSessionRequest(current_token.get_token())
        signed_body = close_session_request.get_signed_close_session_body(self.secret_key)

        url = f"{self.base_url}{self.CLOSE_SESSION_URL}"
        result = self.http_client.post(url, signed_body)

        response = SessionResponse.get_instance(result)
        if response.code != 0:
            raise Exception(f"Close session failed with code {response.code}, {response.message}")
        self.remove_token(user_id)

    def get_token(self, user_id) -> Optional[Token]:
        """从Redis获取token并反序列化为Token对象"""
        cache_key = self.build_cache_key(user_id)
        token_json = REDIS_CONN.get(cache_key)

        if not token_json:
            return None

        try:
            # 将Redis中的JSON字符串反序列化为Token对象
            return Token.from_json(token_json)
        except JsonParseException as e:
            print(f"Failed to deserialize token from Redis: {e}")
            # 如果反序列化失败，删除无效的缓存
            self.remove_token(user_id=user_id)
            return None

    def cache_token(self, user_id, token: Token, exp: int = 1200):
        """将Token对象序列化后存储到Redis"""
        cache_key = self.build_cache_key(user_id)
        try:
            # 将Token对象转换为JSON字符串
            token_json = token.to_json_string()
            REDIS_CONN.set(cache_key, token_json, exp)
        except Exception as e:
            print(f"Failed to cache token: {e}")

    def remove_token(self, user_id):
        """删除Redis中的token缓存"""
        cache_key = self.build_cache_key(user_id)
        REDIS_CONN.delete(cache_key)

    def build_cache_key(self, user_id) -> str:
        """构建缓存键"""
        return f"{user_id}-{self.appId}-token"


# 使用示例
if __name__ == "__main__":
    # 示例用法
    from rag.jyj import sys_userId

    try:
        signer = Signer
        digest = signer.hmac_sha256("6cb28fd1-7630-4911-9c4d-cbc10435e3b4", "12345678".encode("utf-8"))
        print(digest)

        requestId = RequestId()
        requestId.digest = digest
        requestId.requestId = "6cb28fd1-7630-4911-9c4d-cbc10435e3b4"
        requestId_json = requestId.to_json_string()
        encoded_request = base64.b64encode(requestId_json.encode('utf-8')).decode('utf-8')
        print(encoded_request)
        userId = "60a974aa-2272-478d-b4e9-69b6f749dd5c",

        # 创建API认证客户端
        api_author = ApiAuthor(
            appId="4332a923-1db5-41ce-9027-9e2e9018588b",
            secret_key="ed483bf1d8f827e987b91fbe789250a5911a28fd7566fdba710006e2cf57053c",
            base_url="https://222.88.157.130:8880"
        )

        # 生成认证头
        headers = api_author.generate_auth_request_headers(userId)
        print("Generated headers:", headers)

        # 使用headers进行API调用...
        # requests.get("https://222.88.157.130:8880", headers=headers)

        # 关闭会话
        api_author.close_current_token(sys_userId)

    except Exception as e:
        print(f"Error: {e}")

"""
{"code":"0","message":"Wow, it worked!","data":{"token":"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzZHQtbGxtc3MtYXBpLWF1dGhvciIsInN1YiI6IjQzMzJhOTIzLTFkYjUtNDFjZS05MDI3LTllMmU5MDE4NTg4YiIsImlhdCI6MTc2MzQ1MTA2OSwiZXhwIjoxNzYzNDUyODY5LCJhcHBJZCI6IjQzMzJhOTIzLTFkYjUtNDFjZS05MDI3LTllMmU5MDE4NTg4YiIsInVzZXJJZCI6IjYwYTk3NGFhLTIyNzItNDc4ZC1iNGU5LTY5YjZmNzQ5ZGQ1YyJ9.SYl2S5tqEp1F5-Z9yBont5t2xQhR2fdMLgBovLEQ1LE"}}
flLqyCtRMut7a184K0mv8JpGVXJGRVhZEBk/aI4zGBk=
9EyMOGzxwqtTBNIjiOyaTRPYgqL3hhP+sv0RwuQv9FY=

flLqyCtRMut7a184K0mv8JpGVXJGRVhZEBk/aI4zGBk=
"""
