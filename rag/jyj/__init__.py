from api.utils import get_base_config
from rag.jyj.kb_api import KBPolicyClient

jy_config = get_base_config("jyj", {})
enable = jy_config.get("enable", False)
use_gateway = jy_config.get("use_gateway", False)
sys_userId = jy_config.get("test_userId")
llm_monitor_config = jy_config.get("llm_monitor", {})
kb_monitor_config = jy_config.get("kb_monitor", {})
base_url = jy_config.get("base_url")
llm_monitor_app_id = llm_monitor_config.get("app_id")
llm_url = llm_monitor_config.get("llm_url")
llm_monitor_secret_key = llm_monitor_config.get("secret_key")
kb_monitor_app_id = kb_monitor_config.get("app_id")
kb_monitor_secret_key = kb_monitor_config.get("secret_key")
kb_api_url = kb_monitor_config.get("api_url")
company = '电信数智黔灵团队'
product = '黔灵知识库'

if enable:
    kb_policy_client = KBPolicyClient(
        base_url=base_url,
        company=company,
        product=product,
        product_id=kb_monitor_app_id,
        verify_ssl=False
    )
else:
    kb_policy_client = None
