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
Canvas 监控模块
提供对 Canvas 执行流程的监控功能
"""

import time
import logging
from typing import Any, Callable, Dict, Optional
from functools import wraps

from langfuse import Langfuse
from .config import config_manager
from .safety_guard import safety_guard

logger = logging.getLogger(__name__)


class CanvasMonitor:
    """Canvas 监控类"""
    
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
                logger.info(f"Canvas 监控系统已初始化: {self.config.host}")
            except Exception as e:
                logger.warning(f"Canvas 监控初始化失败: {e}")
                self.langfuse = None
                self.config.enabled = False
        else:
            self.langfuse = None
            if self.config.enabled:
                logger.warning("Canvas 监控已启用但缺少配置，已禁用监控")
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
    
    def monitor_canvas_execution(self):
        """Canvas 执行监控装饰器"""
        
        def decorator(func: Callable) -> Callable:
            @wraps(func)
            def wrapper(*args, **kwargs):
                if not self.config.enabled or not self.config.canvas_level_monitoring:
                    return func(*args, **kwargs)

                # 自动提取 Canvas 信息
                model_name, model_type, tenant_id = self._extract_canvas_info(args, kwargs)
                
                # 创建 Canvas 级别的 span
                try:
                    # 创建 Canvas 级别的 span - 使用正确的 Langfuse API
                    span = self.langfuse.start_span(
                        name=f"Canvas-Execution-{model_name}",
                        input=self._extract_canvas_input_data(args, kwargs),
                        metadata={
                            "model_name": model_name,
                            "model_type": model_type,
                            "tenant_id": tenant_id,
                            "function": func.__name__,
                            "execution_type": "canvas"
                        }
                    )
                    
                    start_time = time.time()

                    try:
                        # 执行 Canvas 函数
                        result = func(*args, **kwargs)
                        
                        # 记录成功
                        span.update(
                            output=self._extract_canvas_output_data(result),
                            status_message="Canvas execution completed successfully"
                        )
                        
                        logger.info(f"Canvas 执行成功: {model_name} ({model_type}), 耗时: {(time.time() - start_time) * 1000:.2f}ms")
                        
                        return result

                    except Exception as e:
                        # 记录错误
                        span.update(
                            status_message=str(e),
                            level="ERROR"
                        )
                        
                        logger.error(f"Canvas 执行失败: {model_name} ({model_type}), 错误: {e}")
                        raise

                    finally:
                        # 结束 span
                        span.end()
                                
                except Exception as e:
                    logger.warning(f"Canvas 监控失败: {e}")
                    # 如果监控失败，仍然执行原函数
                    return func(*args, **kwargs)

            return wrapper

        return decorator
    
    def _extract_canvas_input_data(self, args, kwargs) -> Dict[str, Any]:
        """提取 Canvas 输入数据"""
        from agent.canvas import Canvas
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
            return {"error": f"提取 Canvas 输入数据失败: {e}"}
    
    def _extract_canvas_output_data(self, result) -> Dict[str, Any]:
        """提取 Canvas 输出数据"""
        try:
            if isinstance(result, str):
                return {"content": result, "type": "string"}
            elif isinstance(result, dict):
                return {"content": result, "type": "dict"}
            elif hasattr(result, '__iter__') and not isinstance(result, (str, bytes)):
                return {
                    "content": "<generator_object>",
                    "type": "generator",
                    "description": "Canvas 流式响应生成器"
                }
            else:
                return {"content": str(result), "type": "unknown"}
        except Exception as e:
            return {"error": f"提取 Canvas 输出数据失败: {e}"}


# 全局 Canvas 监控实例
canvas_monitor = CanvasMonitor()


# 便捷装饰器函数
def monitor_canvas_execution():
    """Canvas 执行监控装饰器"""
    return canvas_monitor.monitor_canvas_execution() 
    