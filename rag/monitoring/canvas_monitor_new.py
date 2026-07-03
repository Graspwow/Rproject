"""
Canvas 监控模块
提供对 Canvas 执行流程的监控功能
支持请求级别的追踪链路 (Langfuse 3.0.0 版本)
"""

import time
import logging
from typing import Any, Callable, Dict, Optional
from functools import wraps
from contextvars import ContextVar

from langfuse import observe, get_client
from .config import config_manager
from .safety_guard import safety_guard

logger = logging.getLogger(__name__)

# 使用 ContextVar 存储当前请求的信息和 trace 上下文
current_request_id = ContextVar('current_request_id', default=None)
current_request_metadata = ContextVar('current_request_metadata', default=None)
current_trace_context = ContextVar('current_trace_context', default=None)


class CanvasMonitor:
    """Canvas 监控类"""

    def __init__(self):
        self.config = config_manager.langfuse_config
        self.safety_guard = safety_guard

        # 获取 Langfuse 客户端
        try:
            self.langfuse = get_client()
            if self.config.enabled:
                logger.info(f"Canvas 监控系统已初始化 (Langfuse 3.0): {self.config.host}")
        except Exception as e:
            logger.warning(f"Canvas 监控初始化失败: {e}")
            self.langfuse = None
            self.config.enabled = False

    def _extract_canvas_info(self, args, kwargs) -> tuple[str, str, str]:
        """从函数参数中提取 Canvas 信息"""
        try:
            model_name = "unknown"
            model_type = "canvas"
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
                elif 'conversation_id' in req and 'app_id' in req and 'user_id' in req:
                    tenant_id = req['user_id']

            # 提取模型名称
            if isinstance(req, dict):
                if 'model' in req:
                    model_name = req['model']
                elif 'llm_name' in req:
                    model_name = req['llm_name']

            return model_name, model_type, tenant_id

        except Exception as e:
            logger.warning(f"提取 Canvas 信息失败: {e}")
            return "unknown", "canvas", "unknown"

    def _generate_request_id(self, args, kwargs) -> str:
        """生成请求ID"""
        import uuid

        # 尝试从请求中提取已有的 request_id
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

        if isinstance(req, dict) and 'request_id' in req:
            return req['request_id']

        # 生成新的 request_id
        return str(uuid.uuid4())

    def monitor_canvas_execution(self):
        """
        Canvas 执行监控装饰器 - 请求级别 (Langfuse 3.0)
        这个装饰器会创建一个新的 trace，所有嵌套的 @observe 调用都会成为这个 trace 的子 span
        """

        def decorator(func: Callable) -> Callable:
            # 只有在启用时才应用监控
            if not self.config.enabled or not self.config.canvas_level_monitoring:
                return func

            @wraps(func)
            def wrapper(*args, **kwargs):
                if not self.langfuse:
                    return func(*args, **kwargs)

                try:
                    # 生成请求ID
                    request_id = self._generate_request_id(args, kwargs)

                    # 提取 Canvas 信息
                    model_name, model_type, tenant_id = self._extract_canvas_info(args, kwargs)

                    # 提取输入数据
                    input_data = self._extract_canvas_input_data(args, kwargs)

                    # 设置 trace 的 metadata
                    metadata = {
                        "request_id": request_id,
                        "model_name": model_name,
                        "model_type": model_type,
                        "tenant_id": tenant_id,
                        "function": func.__name__,
                        "execution_type": "canvas"
                    }

                    # 保存到 context
                    current_request_id.set(request_id)
                    current_request_metadata.set(metadata)

                    # 使用 observe 装饰器创建根 span，这会创建一个新的 trace
                    @observe(
                        name=f"Canvas-{func.__name__}",
                        input=input_data,
                        metadata=metadata
                    )
                    def traced_function():
                        # 更新 trace 属性
                        self.langfuse.update_current_trace(
                            name=f"Canvas-Request-{model_name}",
                            user_id=tenant_id,
                            session_id=input_data.get("conversation_id"),
                            tags=[model_type, "canvas_request"],
                            metadata=metadata
                        )

                        start_time = time.time()

                        try:
                            # 执行 Canvas 函数
                            # 在这个函数内部调用的所有 @observe 装饰的函数
                            # 都会自动成为这个 trace 的子 span
                            result = func(*args, **kwargs)

                            # 提取输出数据
                            output_data = self._extract_canvas_output_data(result)

                            # 更新当前 span 输出 - 使用正确的 Langfuse 3.0 API
                            self.langfuse.update_current_generation(
                                output=output_data,
                                metadata={
                                    "status": "success",
                                    "duration_ms": (time.time() - start_time) * 1000
                                }
                            )

                            # 更新 trace 输出
                            self.langfuse.update_current_trace(
                                output=output_data
                            )

                            logger.info(
                                f"Canvas 执行成功: {model_name} ({model_type}), 耗时: {(time.time() - start_time) * 1000:.2f}ms")

                            return result

                        except Exception as e:
                            # 更新错误信息
                            self.langfuse.update_current_generation(
                                output={"error": str(e)},
                                level="ERROR",
                                status_message=str(e),
                                metadata={
                                    "status": "error",
                                    "error_message": str(e),
                                    "duration_ms": (time.time() - start_time) * 1000
                                }
                            )

                            logger.error(f"Canvas 执行失败: {model_name} ({model_type}), 错误: {e}")
                            raise

                        finally:
                            # 清理 context
                            current_request_id.set(None)
                            current_request_metadata.set(None)
                            current_trace_context.set(None)

                    return traced_function()

                except Exception as monitor_error:
                    # 如果监控本身出错，记录但不影响业务
                    logger.warning(f"Canvas 监控出错: {monitor_error}", exc_info=True)
                    return func(*args, **kwargs)

            return wrapper

        return decorator

    def monitor_component_execution(self, component_name: str = None):
        """
        组件执行监控装饰器 - 在同一个 trace 下创建 span (Langfuse 3.0)

        重要：这个装饰器使用 @observe，会自动在当前 trace 下创建 span
        只要它是在 monitor_canvas_execution 装饰的函数内部调用的
        """

        def decorator(func: Callable) -> Callable:
            # 只有在启用时才应用监控
            if not self.config.enabled or not self.config.component_level_monitoring:
                return func

            comp_name = component_name or func.__name__

            # 使用 @observe 装饰器，它会自动检测当前的 trace 上下文
            # 并将这个函数作为 span 添加到当前 trace
            @wraps(func)
            @observe(name=f"Component-{comp_name}")
            def wrapper(*args, **kwargs):
                if not self.langfuse:
                    return func(*args, **kwargs)

                try:
                    # 获取当前请求的 metadata
                    request_metadata = current_request_metadata.get()

                    # 更新当前 span 的 metadata
                    metadata = {
                        "component_name": comp_name,
                        "function": func.__name__
                    }

                    if request_metadata:
                        metadata.update(request_metadata)

                    # 更新当前观察的输入和元数据 - 使用正确的 Langfuse 3.0 API
                    self.langfuse.update_current_generation(
                        input=self._extract_component_input(args, kwargs),
                        metadata=metadata
                    )

                    start_time = time.time()

                    try:
                        # 执行组件函数
                        result = func(*args, **kwargs)

                        # 更新输出 - 使用正确的 Langfuse 3.0 API
                        self.langfuse.update_current_generation(
                            output=self._extract_component_output(result),
                            metadata={
                                "status": "success",
                                "duration_ms": (time.time() - start_time) * 1000
                            }
                        )

                        logger.debug(f"组件 {comp_name} 执行成功, 耗时: {(time.time() - start_time) * 1000:.2f}ms")

                        return result

                    except Exception as e:
                        # 记录错误 - 使用正确的 Langfuse 3.0 API
                        self.langfuse.update_current_generation(
                            output={"error": str(e)},
                            level="ERROR",
                            status_message=str(e),
                            metadata={
                                "status": "error",
                                "error_message": str(e),
                                "duration_ms": (time.time() - start_time) * 1000
                            }
                        )

                        logger.error(f"组件 {comp_name} 执行失败: {e}")
                        raise

                except Exception as monitor_error:
                    # 如果监控本身出错，记录但不影响业务
                    logger.warning(f"组件监控出错: {monitor_error}", exc_info=True)
                    return func(*args, **kwargs)

            return wrapper

        return decorator

    def _extract_canvas_input_data(self, args, kwargs) -> Dict[str, Any]:
        """提取 Canvas 输入数据"""
        try:
            input_data = {
                "args_count": len(args),
                "kwargs_keys": list(kwargs.keys())
            }

            # 从请求参数中提取信息
            req = {}
            if 'req' in kwargs:
                req = kwargs['req']
            elif args and isinstance(args[0], list):
                req["message"] = args[0][-1][-1] if args[0] and args[0][-1] else ""
            elif args and isinstance(args[0], dict):
                req = args[0]
            else:
                try:
                    from agent.canvas import Canvas
                    if args and isinstance(args[0], Canvas):
                        req = args[0].__dict__
                except:
                    pass

            if not req:
                try:
                    from flask import request
                    req = request.json if request else {}
                except:
                    req = {}

            if isinstance(req, dict):
                # 提取 Canvas 相关信息
                if 'conversation_id' in req:
                    input_data["conversation_id"] = req['conversation_id']
                if 'app_id' in req:
                    input_data["app_id"] = req['app_id']
                if 'user_id' in req:
                    input_data["user_id"] = req['user_id']
                if 'message' in req:
                    input_data["user_message"] = req['message']
                if 'stream' in req:
                    input_data["stream"] = req['stream']
                if 'params' in req:
                    input_data["params"] = req['params']

            return input_data
        except Exception as e:
            logger.warning(f"提取 Canvas 输入数据失败: {e}")
            return {"error": f"提取失败: {e}"}

    def _extract_canvas_output_data(self, result) -> Dict[str, Any]:
        """提取 Canvas 输出数据"""
        try:
            if isinstance(result, str):
                return {"content": result[:500], "type": "string"}
            elif isinstance(result, dict):
                return {"content": str(result)[:500], "type": "dict"}
            elif hasattr(result, '__iter__') and not isinstance(result, (str, bytes)):
                return {
                    "content": "<generator_object>",
                    "type": "generator",
                    "description": "Canvas 流式响应生成器"
                }
            else:
                return {"content": str(result)[:500], "type": "unknown"}
        except Exception as e:
            logger.warning(f"提取 Canvas 输出数据失败: {e}")
            return {"error": f"提取失败: {e}"}

    def _extract_component_input(self, args, kwargs) -> Dict[str, Any]:
        """提取组件输入数据"""
        try:
            input_data = {}

            # 提取关键参数
            if args:
                input_data["args"] = [str(arg)[:200] for arg in args[:3]]  # 限制长度和数量

            if kwargs:
                input_data["kwargs"] = {
                    k: str(v)[:200] for k, v in list(kwargs.items())[:5]  # 限制长度和数量
                }

            return input_data
        except Exception as e:
            logger.warning(f"提取组件输入失败: {e}")
            return {"error": f"提取失败: {e}"}

    def _extract_component_output(self, result) -> Dict[str, Any]:
        """提取组件输出数据"""
        try:
            if result is None:
                return {"content": None, "type": "none"}
            elif isinstance(result, (str, int, float, bool)):
                return {"content": str(result)[:500], "type": type(result).__name__}
            elif isinstance(result, dict):
                return {"content": str(result)[:500], "type": "dict"}
            elif isinstance(result, list):
                return {"content": f"List with {len(result)} items", "type": "list"}
            else:
                return {"content": str(result)[:500], "type": type(result).__name__}
        except Exception as e:
            logger.warning(f"提取组件输出失败: {e}")
            return {"error": f"提取失败: {e}"}


# 全局 Canvas 监控实例
canvas_monitor = CanvasMonitor()


# 便捷装饰器函数
def monitor_canvas_execution():
    """
    Canvas 执行监控装饰器 - 请求级别 (Langfuse 3.0)

    使用方式：
    @monitor_canvas_execution()
    def my_canvas_function(req):
        # 这里会创建一个新的 trace
        component1()  # 这些会成为 trace 的子 span
        component2()
        return result
    """
    return canvas_monitor.monitor_canvas_execution()


def monitor_component_execution(component_name: str = None):
    """
    组件执行监控装饰器 - 在同一个 trace 下创建 span (Langfuse 3.0)

    使用方式：
    @monitor_component_execution(component_name="MyComponent")
    def component1():+
        # 如果在 monitor_canvas_execution 装饰的函数内调用
        # 会自动成为那个 trace 的子 span
        return result
    """
    return canvas_monitor.monitor_component_execution(component_name)