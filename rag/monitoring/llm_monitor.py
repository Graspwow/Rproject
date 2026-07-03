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

"""
LLM 监控模块
提供对 LLM 调用的监控和安全检查
"""

import time
import logging
import traceback
from typing import Any, Callable, Dict, Optional
from functools import wraps

from langfuse import Langfuse
from .config import config_manager, MonitorMetrics
from .safety_guard import safety_guard

logger = logging.getLogger(__name__)


class LLMMonitor:
    """LLM 监控类"""
    
    def __init__(self):
        self.config = config_manager.langfuse_config
        self.safety_guard = safety_guard
        
        # 初始化 Langfuse 客户端
        if (self.config.enabled):
            try:
                self.langfuse = Langfuse(
                    public_key=self.config.public_key,
                    secret_key=self.config.secret_key,
                    host=self.config.host
                )
                logger.info(f"LLM 监控系统已初始化: {self.config.host}")
            except Exception as e:
                logger.warning(f"LLM 监控初始化失败: {e}")
                self.langfuse = None
                self.config.enabled = False
        else:
            self.langfuse = None
            if self.config.enabled:
                logger.warning("LLM 监控已启用但缺少配置，已禁用监控")
                self.config.enabled = False
    
    def _extract_model_info(self, args, kwargs) -> tuple[str, str, str]:
        """从函数参数中提取模型信息"""
        try:
            model_name = "unknown"
            model_type = "llm"
            tenant_id = "unknown"
            
            # 从请求参数中提取信息
            req = None
            if 'req' in kwargs:
                req = kwargs['req']
            elif args and isinstance(args[0], dict):
                req = args[0]
            else:
                try:
                    from flask import request
                    req = request.json if request else {}
                except:
                    req = {}
            
            # 提取租户ID
            if isinstance(req, dict):
                if 'tenant_id' in req:
                    tenant_id = req['tenant_id']
                elif 'user_id' in req:
                    tenant_id = req['user_id']
            
            # 提取模型名称
            if isinstance(req, dict):
                if 'model' in req:
                    model_name = req['model']
                elif 'llm_name' in req:
                    model_name = req['llm_name']
            
            return model_name, model_type, tenant_id
            
        except Exception as e:
            logger.warning(f"提取模型信息失败: {e}")
            return "unknown", "llm", "unknown"
    
    def _extract_user_input(self, args, kwargs) -> str:
        """提取用户输入"""
        from agent.canvas import Canvas
        try:
            req = {}
            if 'req' in kwargs:
                req = kwargs['req']
            elif args and isinstance(args[0], list):
                req["message"] = args[0][-1][-1]
            elif args and isinstance(args[0], dict):
                req = args[0]
            elif args and isinstance(args[0], Canvas):
                req = args[0].__dict__
            else:
                try:
                    from flask import request
                    req = request.json if request else {}
                except:
                    req = {}

            if isinstance(req, dict):
                if 'message' in req and req['message']:
                    return str(req['message'])
                
                if 'messages' in req and req['messages']:
                    messages = req['messages']
                    for msg in reversed(messages):
                        if msg.get('role') == 'user':
                            content = msg.get('content', '')
                            if content:
                                return str(content)

            return ""
            
        except Exception as e:
            logger.error(f"提取用户输入失败: {e}")
            return ""
    
    def _extract_output_text(self, result) -> str:
        """提取输出文本"""
        try:
            if isinstance(result, str):
                return result
            elif isinstance(result, dict):
                return result.get('answer', str(result))
            elif hasattr(result, 'answer'):
                return result.answer
            else:
                return str(result)
        except Exception as e:
            logger.error(f"提取输出文本失败: {e}")
            return ""
    
    def monitor_llm_call(self):
        """LLM 调用监控装饰器"""
        
        def decorator(func: Callable) -> Callable:
            @wraps(func)
            def wrapper(*args, **kwargs):
                if not self.config.enabled:
                    return func(*args, **kwargs)

                # 自动提取模型信息
                model_name, model_type, tenant_id = self._extract_model_info(args, kwargs)
                
                metrics = MonitorMetrics(
                    model_name=model_name,
                    model_type=model_type,
                    tenant_id=tenant_id
                )

                observation_name = f"{model_name}-{model_type}"
                metadata = {
                    "model_name": model_name,
                    "model_type": model_type,
                    "tenant_id": tenant_id,
                    "function": func.__name__
                }

                try:
                    # 创建 span - 使用正确的 Langfuse API
                    span = self.langfuse.start_span(
                        name=observation_name,
                        input=self._extract_input_data(args, kwargs),
                        metadata=metadata
                    )
                    
                    start_time = time.time()

                    try:
                        # 执行函数
                        result = func(*args, **kwargs)

                        # 记录指标
                        metrics.latency_ms = (time.time() - start_time) * 1000
                        metrics.success = True

                        # 检查安全拦截
                        if isinstance(result, dict) and result.get("safety_intercepted", False):
                            metrics.safety_intercepted = True
                            metrics.safety_reason = result.get("safety_reason")
                            logger.info(f"LLM 安全拦截: {metrics.safety_reason}")

                        # 记录输出
                        output_data = self._extract_output_data(result)
                        span.update(output=output_data)

                        logger.info(f"LLM 调用成功: {model_name} ({model_type}), 耗时: {metrics.latency_ms:.2f}ms")

                        return result

                    except Exception as e:
                        metrics.latency_ms = (time.time() - start_time) * 1000
                        metrics.success = False
                        metrics.error_message = str(e)

                        # 错误记录
                        if self.config.error_tracking:
                            span.update(
                                status_message=str(e),
                                level="ERROR"
                            )

                        logger.error(f"LLM 调用失败: {model_name} ({model_type}), 错误: {e}")
                        raise

                    finally:
                        # 记录性能指标
                        if self.config.performance_monitoring:
                            self._log_metrics(span, metrics)
                        
                        # 结束 span
                        span.end()
                                
                except Exception as e:
                    logger.warning(f"LLM 监控失败: {e}")
                    # 如果监控失败，仍然执行原函数
                    return func(*args, **kwargs)

            return wrapper

        return decorator
    
    def safe_llm_call(self):
        """安全的 LLM 调用装饰器"""
        
        def decorator(func: Callable) -> Callable:
            @wraps(func)
            def wrapper(*args, **kwargs):
                if not self.safety_guard.config.enabled:
                    return func(*args, **kwargs)

                # 自动提取模型信息
                model_name, model_type, tenant_id = self._extract_model_info(args, kwargs)

                # 提取用户输入
                user_input = self._extract_user_input(args, kwargs)

                # 输入安全检查
                if self.safety_guard.config.input_validation and user_input:
                    is_safe, reason = self.safety_guard.check_input(user_input)
                    if not is_safe:
                        logger.warning(f"输入安全检查失败: {reason}")
                        return self.safety_guard.create_safe_response(reason)

                # 执行模型调用
                try:
                    result = func(*args, **kwargs)

                    # 输出安全检查
                    if self.safety_guard.config.output_validation:
                        output_text = self._extract_output_text(result)
                        is_safe, reason = self.safety_guard.check_output(output_text)

                        if not is_safe:
                            logger.warning(f"输出安全检查失败: {reason}")
                            # 尝试重试
                            for attempt in range(self.safety_guard.config.max_retry):
                                try:
                                    retry_input = self.safety_guard.retry_with_safety_prompt(user_input)
                                    if retry_input:
                                        # 修改输入参数进行重试
                                        modified_kwargs = kwargs.copy()
                                        if 'messages' in modified_kwargs:
                                            modified_kwargs['messages'][-1]['content'] = retry_input
                                        retry_result = func(*args, **modified_kwargs)
                                        
                                        # 检查重试结果
                                        retry_output = self._extract_output_text(retry_result)
                                        retry_safe, _ = self.safety_guard.check_output(retry_output)
                                        if retry_safe:
                                            return retry_result
                                except Exception as e:
                                    logger.error(f"安全重试失败 (尝试 {attempt + 1}): {e}")

                            return self.safety_guard.create_safe_response(reason)

                    return result

                except Exception as e:
                    logger.error(f"模型调用异常: {e}")
                    return self.safety_guard.create_safe_response(f"模型调用错误: {str(e)}")

            return wrapper

        return decorator
    
    def _extract_input_data(self, args, kwargs) -> Dict[str, Any]:
        """提取输入数据"""
        try:
            input_data = {
                "args_count": len(args),
                "kwargs_keys": list(kwargs.keys())
            }

            req = None
            if 'req' in kwargs:
                req = kwargs['req']
            elif args and isinstance(args[0], dict):
                req = args[0]
            else:
                try:
                    from flask import request
                    req = request.json if request else {}
                except:
                    req = {}

            if isinstance(req, dict):
                if 'messages' in req:
                    input_data["messages"] = req['messages']
                if 'message' in req:
                    input_data["user_message"] = req['message']
                if 'system' in req:
                    input_data["system"] = req['system']
                if 'tenant_id' in req:
                    input_data["tenant_id"] = req['tenant_id']
                elif 'user_id' in req:
                    input_data["user_id"] = req['user_id']

            return input_data
        except Exception as e:
            return {"error": f"提取输入数据失败: {e}"}
    
    def _extract_output_data(self, result) -> Dict[str, Any]:
        """提取输出数据"""
        try:
            if isinstance(result, str):
                return {"content": result, "type": "string"}
            elif isinstance(result, dict):
                return {"content": result, "type": "dict"}
            elif hasattr(result, '__iter__') and not isinstance(result, (str, bytes)):
                return {
                    "content": "<generator_object>",
                    "type": "generator",
                    "description": "流式响应生成器"
                }
            else:
                return {"content": str(result), "type": "unknown"}
        except Exception as e:
            return {"error": f"提取输出数据失败: {e}"}
    
    def _log_metrics(self, span: Any, metrics: MonitorMetrics):
        """记录指标到观察中"""
        try:
            metrics_span = span.start_span(
                name="performance_metrics",
                input={
                    "input_tokens": metrics.input_tokens,
                    "output_tokens": metrics.output_tokens,
                    "total_tokens": metrics.total_tokens,
                    "latency_ms": metrics.latency_ms,
                    "cost_usd": metrics.cost_usd
                },
                metadata={
                    "metrics_type": "llm_performance",
                    "success": metrics.success,
                    "safety_intercepted": metrics.safety_intercepted,
                    "error_message": metrics.error_message
                }
            )
            metrics_span.end()
        except Exception as e:
            logger.error(f"记录指标失败: {e}")


# 全局 LLM 监控实例
llm_monitor = LLMMonitor()


# 便捷装饰器函数
def monitor_llm_call():
    """LLM 调用监控装饰器"""
    return llm_monitor.monitor_llm_call()


def safe_llm_call():
    """安全的 LLM 调用装饰器"""
    return llm_monitor.safe_llm_call()


def combined_llm_monitor():
    """组合监控和安全围栏装饰器"""
    
    def decorator(func: Callable) -> Callable:
        @monitor_llm_call()
        @safe_llm_call()
        @wraps(func)
        def wrapper(*args, **kwargs):
            return func(*args, **kwargs)
        
        return wrapper
    
    return decorator


def validate_canvas_run_io():
    """
    针对 canvas_app.run_canvas 的输入输出做安全校验的装饰器。
    - 输入校验：对 request.json['message'] 及 params.value 做敏感词检测。
    - 输出校验：对 answer 字段做敏感词检测。
    - 校验失败时，返回 get_json_result(data=...) 格式的安全响应。
    - 支持流式（Response）和非流式（json）返回。
    """
    from flask import request, Response, has_request_context
    from api.utils.api_utils import get_json_result
    from rag.monitoring.safety_guard import safety_guard
    import functools
    import types
    import json as _json

    def extract_message_and_params(req_dict):
        messages = []
        if 'message' in req_dict and req_dict['message']:
            messages.append(str(req_dict['message']))
        if 'params' in req_dict and isinstance(req_dict['params'], list):
            for p in req_dict['params']:
                if isinstance(p, dict) and 'value' in p and p['value']:
                    messages.append(str(p['value']))
        if "messages" in req_dict and isinstance(req_dict["messages"], list):
            messages.append(req_dict["messages"][-1].get("content"))
        return messages

    def extract_answer_from_response(resp):
        # 尝试从 get_json_result 返回的 Response 或 dict 中提取 answer 字段
        try:
            if isinstance(resp, Response):
                # Flask Response: 解析 json
                data = resp.get_data(as_text=True)
                obj = _json.loads(data)
                if isinstance(obj, dict) and 'data' in obj and isinstance(obj['data'], dict):
                    return obj['data'].get('answer', '')
            elif isinstance(resp, dict):
                if 'data' in resp and isinstance(resp['data'], dict):
                    return resp['data'].get('answer', '')
            return ''
        except Exception:
            return ''

    def make_safe_response(reason, msg_id=None):
        safe = safety_guard.create_safe_response(reason)
        if msg_id:
            safe['msgId'] = msg_id
        return safe

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            req_dict = None
            request_type = ""
            try:
                if has_request_context():
                    req_dict = request.json if request else {}
                    request_type = request.headers["accept"]
                else:
                    req_dict = {}
                    request_type = "*/*"
            except Exception:
                req_dict = {}
            # 输入校验
            def sse(req_dict):
                for text in extract_message_and_params(req_dict):
                    is_safe, reason = safety_guard.check_input(text)
                    if not is_safe:
                        msg_id = req_dict.get('msg_id') or req_dict.get('message_id') or req_dict.get('msgId')
                        def safe_gen():
                            res = make_safe_response(reason, msg_id)
                            yield 'data:' + _json.dumps({"code": 200, "msg": "", "data": res}, ensure_ascii=False) + "\n\n"
                            safe_event = 'data:' + _json.dumps({"code": 200, "msg": "", "data": True}) + '\n\n'
                            yield safe_event
                        return Response(safe_gen(), mimetype="text/event-stream")
                    return None
            
            def normal_check(req_dict):
                for text in extract_message_and_params(req_dict):
                    is_safe, reason = safety_guard.check_input(text)
                    if not is_safe:
                        msg_id = req_dict.get('msg_id') or req_dict.get('message_id') or req_dict.get('msgId')
                        return make_safe_response(reason, msg_id)
                return None
                    
            if request_type == "text/event-stream":
                resp = sse(req_dict)
                if resp is not None:
                    return resp
            else:
                resp = normal_check(req_dict)
                if resp is not None:
                    return resp
            # 执行原函数
            result = func(*args, **kwargs)
            # 流式 SSE 返回
            if isinstance(result, Response) and result.mimetype == 'text/event-stream':
                # 包装生成器，拦截每个事件数据
                orig_iter = result.response
                def safe_stream():
                    last_answer = ""
                    for chunk in orig_iter:
                        try:
                            if isinstance(chunk, bytes):
                                chunk = chunk.decode('utf-8')
                            # SSE: 形如 data:...\n\n
                            if chunk.startswith('data:'):
                                try:
                                    payload = chunk[5:].strip()
                                    obj = _json.loads(payload)
                                    # 只对 answer 字段做输出校验
                                    answer = ''
                                    if 'data' in obj:
                                        if isinstance(obj['data'], dict):
                                            ans = obj['data'].get('answer', '')
                                            if isinstance(ans, dict) and 'answer' in ans:
                                                answer = ans['answer']
                                            elif isinstance(ans, str):
                                                answer = ans
                                        else:
                                            answer = obj['data']
                                    if isinstance(answer, bool) and answer:
                                        is_safe, reason = safety_guard.check_output(last_answer)
                                        if not is_safe:
                                            # 返回安全响应事件
                                            safe = safety_guard.create_safe_response(reason)
                                            yield 'data:' + _json.dumps({"code": 200, "msg": "", "data": safe}, ensure_ascii=False) + '\n\n'
                                            yield 'data:' + _json.dumps({"code": 200, "msg": "", "data": True}) + '\n\n'
                                            return
                                except Exception:
                                    pass
                            
                            last_answer = answer
                            yield chunk
                        except Exception:
                            yield chunk
                result.response = safe_stream()
                return result
            # 非流式返回
            else:
                answer = extract_answer_from_response(result)
                if answer:
                    is_safe, reason = safety_guard.check_output(answer)
                    if not is_safe:
                        msg_id = None
                        # 尝试从 result 中提取 msgId
                        try:
                            if isinstance(result, Response):
                                data = result.get_data(as_text=True)
                                obj = _json.loads(data)
                                if isinstance(obj, dict) and 'data' in obj and isinstance(obj['data'], dict):
                                    msg_id = obj['data'].get('msgId')
                            elif isinstance(result, dict):
                                if 'data' in result and isinstance(result['data'], dict):
                                    msg_id = result['data'].get('msgId')
                        except Exception:
                            pass
                        return make_safe_response(reason, msg_id)
                return result
        return wrapper
    return decorator 