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
新监控系统主入口
用于注册新的业务蓝图，让监控方案真正接管业务
"""

import logging
from flask import Flask

# 使用绝对导入
try:
    from rag.monitoring import canvas_manager, conversation_manager
except ImportError:
    # 如果作为独立脚本运行，使用相对导入
    from .apps import canvas_manager, conversation_manager

logger = logging.getLogger(__name__)


def register_monitoring_blueprints(app: Flask):
    """
    注册新的监控业务蓝图
    
    参数:
        app: Flask 应用实例
    """
    try:
        # 注册 Canvas 应用蓝图
        app.register_blueprint(
            canvas_manager, 
            url_prefix='/canvas/monitoring'
        )
        logger.info("✅ Canvas 监控应用蓝图注册成功")
        
        # 注册 Conversation 应用蓝图
        app.register_blueprint(
            conversation_manager, 
            url_prefix='/conversation/monitoring'
        )
        logger.info("✅ Conversation 监控应用蓝图注册成功")
        
        logger.info("🎉 所有监控业务蓝图注册完成")
        
    except Exception as e:
        logger.error(f"❌ 注册监控业务蓝图失败: {e}")
        raise


def create_monitoring_app():
    """
    创建独立的监控应用（可选）
    
    返回:
        Flask 应用实例
    """
    app = Flask(__name__)
    
    # 注册蓝图
    register_monitoring_blueprints(app)
    
    return app


# 使用示例
if __name__ == "__main__":
    # 创建独立应用
    app = create_monitoring_app()
    
    # 启动应用
    app.run(debug=True, host='0.0.0.0', port=5001) 