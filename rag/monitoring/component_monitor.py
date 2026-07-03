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
组件监控模块
提供对 Canvas 组件的监控功能
"""

import time
import logging
from typing import Any, Callable, Dict, Optional
from functools import wraps

from langfuse import Langfuse
from .config import config_manager, MonitorMetrics
from .safety_guard import safety_guard

logger = logging.getLogger(__name__)


class ComponentMonitor:
    """组件监控类"""
    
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
                logger.info(f"组件监控系统已初始化: {self.config.host}")
            except Exception as e:
                logger.warning(f"组件监控初始化失败: {e}")
                self.langfuse = None
                self.config.enabled = False
        else:
            self.langfuse = None
            if self.config.enabled:
                logger.warning("组件监控已启用但缺少配置，已禁用监控")
                self.config.enabled = False
    
    def _extract_component_info(self, args, kwargs) -> tuple[str, str, str, str, str]:
        """从函数参数中提取组件信息"""
        try:
            model_name = "unknown"
            model_type = "component"
            tenant_id = "unknown"
            component_id = "unknown"
            component_name = "unknown"
            
            # 从组件参数中提取信息
            if args and hasattr(args[0], 'component_name'):
                component_name = args[0].component_name
            if args and hasattr(args[0], '_id'):
                component_id = args[0]._id
            if args and hasattr(args[0], '_canvas') and hasattr(args[0]._canvas, '_tenant_id'):
                tenant_id = args[0]._canvas._tenant_id or "unknown"
            
            # 从请求参数中提取模型信息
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
            
            return model_name, model_type, tenant_id, component_id, component_name
            
        except Exception as e:
            logger.warning(f"提取组件信息失败: {e}")
            return "unknown", "component", "unknown", "unknown", "unknown"
    
    def monitor_component_call(self, component_id: str = "", component_name: str = ""):
        """组件调用监控装饰器"""
        
        def decorator(func: Callable) -> Callable:
            @wraps(func)
            def wrapper(*args, **kwargs):
                if not self.config.enabled or not self.config.component_level_monitoring:
                    return func(*args, **kwargs)

                # 自动提取组件信息
                model_name, model_type, tenant_id, auto_comp_id, auto_comp_name = self._extract_component_info(args, kwargs)
                
                # 使用提供的组件信息或自动提取的信息
                comp_id = component_id or auto_comp_id
                comp_name = component_name or auto_comp_name

                metrics = MonitorMetrics(
                    model_name=model_name,
                    model_type=model_type,
                    tenant_id=tenant_id,
                    component_id=comp_id,
                    component_name=comp_name
                )

                observation_name = f"{comp_name}-{comp_id}"
                metadata = {
                    "model_name": model_name,
                    "model_type": model_type,
                    "tenant_id": tenant_id,
                    "component_id": comp_id,
                    "component_name": comp_name,
                    "function": func.__name__
                }

                try:
                    # 创建 span - 使用正确的 Langfuse API
                    span = self.langfuse.start_span(
                        name=observation_name,
                        input=self._extract_component_input_data(args, kwargs),
                        metadata=metadata
                    )
                    
                    start_time = time.time()

                    try:
                        # 执行组件
                        result = func(*args, **kwargs)

                        # 记录指标
                        metrics.latency_ms = (time.time() - start_time) * 1000
                        metrics.success = True

                        # 检查安全拦截
                        if isinstance(result, dict) and result.get("safety_intercepted", False):
                            metrics.safety_intercepted = True
                            metrics.safety_reason = result.get("safety_reason")
                            logger.info(f"组件安全拦截: {comp_name} ({comp_id}) - {metrics.safety_reason}")

                        # 记录输出
                        output_data = self._extract_component_output_data(result)
                        span.update(output=output_data)

                        logger.info(f"组件执行成功: {comp_name} ({comp_id}), 耗时: {metrics.latency_ms:.2f}ms")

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

                        logger.error(f"组件执行失败: {comp_name} ({comp_id}), 错误: {e}")
                        raise

                    finally:
                        # 记录性能指标
                        if self.config.performance_monitoring:
                            self._log_component_metrics(span, metrics)
                        
                        # 结束 span
                        span.end()
                                
                except Exception as e:
                    logger.warning(f"组件监控失败: {e}")
                    # 如果监控失败，仍然执行原函数
                    return func(*args, **kwargs)

            return wrapper

        return decorator
    
    def _extract_component_input_data(self, args, kwargs) -> Dict[str, Any]:
        """提取组件输入数据"""
        try:
            input_data = {
                "args_count": len(args),
                "kwargs_keys": list(kwargs.keys())
            }

            # 从组件参数中提取信息
            if args and hasattr(args[0], 'component_name'):
                input_data["component_name"] = args[0].component_name
            if args and hasattr(args[0], '_id'):
                input_data["component_id"] = args[0]._id
            if args and hasattr(args[0], '_canvas'):
                input_data["canvas_tenant_id"] = getattr(args[0]._canvas, '_tenant_id', 'unknown')

            return input_data
        except Exception as e:
            return {"error": f"提取组件输入数据失败: {e}"}
    
    def _extract_component_output_data(self, result) -> Dict[str, Any]:
        """提取组件输出数据"""
        try:
            if isinstance(result, str):
                return {"content": result, "type": "string"}
            elif isinstance(result, dict):
                return {"content": result, "type": "dict"}
            elif hasattr(result, '__iter__') and not isinstance(result, (str, bytes)):
                return {
                    "content": "<generator_object>",
                    "type": "generator",
                    "description": "组件流式响应生成器"
                }
            else:
                return {"content": str(result), "type": "unknown"}
        except Exception as e:
            return {"error": f"提取组件输出数据失败: {e}"}
    
    def _log_component_metrics(self, span: Any, metrics: MonitorMetrics):
        """记录组件指标到观察中"""
        try:
            metrics_span = span.start_span(
                name="component_performance_metrics",
                input={
                    "component_id": metrics.component_id,
                    "component_name": metrics.component_name,
                    "input_tokens": metrics.input_tokens,
                    "output_tokens": metrics.output_tokens,
                    "total_tokens": metrics.total_tokens,
                    "latency_ms": metrics.latency_ms,
                    "cost_usd": metrics.cost_usd
                },
                metadata={
                    "metrics_type": "component_performance",
                    "success": metrics.success,
                    "safety_intercepted": metrics.safety_intercepted,
                    "error_message": metrics.error_message
                }
            )
            metrics_span.end()
        except Exception as e:
            logger.error(f"记录组件指标失败: {e}")


# 全局组件监控实例
component_monitor = ComponentMonitor()


# 便捷装饰器函数
def monitor_component_call(component_id: str = "", component_name: str = ""):
    """组件调用监控装饰器"""
    return component_monitor.monitor_component_call(component_id, component_name) 