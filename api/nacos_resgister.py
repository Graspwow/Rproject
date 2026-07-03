import logging
import atexit
import signal
import sys

from api.utils import get_base_config

from nacos import NacosClient

logger = logging.getLogger(__name__)

class NacosConfig:

    nacos_config = get_base_config("nacos", {})
    NACOS_SERVER = nacos_config.get("host", "127.0.0.1:8848")
    NACOS_NAMESPACE = nacos_config.get("namespace", "public")
    NACOS_USERNAME = nacos_config.get("username", "nacos")
    NACOS_PASSWORD = nacos_config.get("password", "nacos")

    server = get_base_config("ragflow", {})
    print(server)
    SERVICE_NAME = server.get("server_name", "xingtu-rag")
    SERVICE_IP = server.get("host", "0.0.0.0")
    SERVICE_PORT = server.get("http_port", 9380)


class NacosServiceManager:
    def __init__(self):
        self.client = NacosClient(
            server_addresses=NacosConfig.NACOS_SERVER,
            namespace=NacosConfig.NACOS_NAMESPACE,
            username=NacosConfig.NACOS_USERNAME,
            password=NacosConfig.NACOS_PASSWORD
        )
        self.registered = False

    def register_service(self, max_retries: int = 3) -> None:
        """注册服务到 Nacos（支持重试）"""
        for attempt in range(max_retries):
            try:
                self.client.add_naming_instance(
                    service_name=NacosConfig.SERVICE_NAME,
                    ip=NacosConfig.SERVICE_IP,
                    port=NacosConfig.SERVICE_PORT,
                    group_name=NacosConfig.SERVICE_GROUP,
                    ephemeral=True
                )
                self.registered = True
                logger.info(f"Service {NacosConfig.SERVICE_NAME} registered to Nacos.")
                return
            except Exception as e:
                logger.error(f"Registration failed (attempt {attempt + 1}/{max_retries}): {str(e)}")
                if attempt == max_retries - 1:
                    raise RuntimeError("Failed to register service after retries.")

    def deregister_service(self) -> None:
        """从 Nacos 注销服务"""
        if self.registered:
            try:
                self.client.remove_naming_instance(
                    service_name=NacosConfig.SERVICE_NAME,
                    ip=NacosConfig.SERVICE_IP,
                    port=NacosConfig.SERVICE_PORT,
                    group_name=NacosConfig.SERVICE_GROUP
                )
                logger.info(f"Service {NacosConfig.SERVICE_NAME} deregistered from Nacos.")
            except Exception as e:
                logger.error(f"Deregistration failed: {str(e)}")
            finally:
                self.registered = False

    def start_heartbeat(self) -> None:
        """启动心跳线程（SDK 自动维护，无需手动调用）"""
        # nacos-sdk-python 会自动发送心跳，无需额外实现

    def graceful_shutdown(self) -> None:
        """优雅关闭：注销服务并清理资源"""
        self.deregister_service()
        sys.exit(0)

# 单例模式初始化
nacos_manager = NacosServiceManager()

def setup_nacos() -> None:
    # 注册退出时的清理逻辑
    atexit.register(nacos_manager.deregister_service)
    # 捕获终止信号（如 Docker/K8s 的 SIGTERM）
    signal.signal(signal.SIGTERM, lambda signum, frame: nacos_manager.graceful_shutdown())
    signal.signal(signal.SIGINT, lambda signum, frame: nacos_manager.graceful_shutdown())
    # 注册服务
    nacos_manager.register_service()