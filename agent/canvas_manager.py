import threading
from typing import Dict
from agent.canvas import Canvas


class CanvasManager:
    """Canvas 实例管理器，用于管理所有活跃的 Canvas 实例"""

    def __init__(self):
        self._canvases: Dict[str, Canvas] = {}
        self._lock = threading.Lock()

    def get_canvas(self, canvas_id: str, dsl: str = None, tenant_id: str = None) -> Canvas:
        """
        获取或创建 Canvas 实例

        Args:
            canvas_id: Canvas 实例的唯一标识符
            dsl: 创建新 Canvas 实例时需要的 DSL
            tenant_id: 租户 ID

        Returns:
            Canvas: 对应的 Canvas 实例
        """
        with self._lock:
            if canvas_id in self._canvases and dsl is None:
                return self._canvases[canvas_id]

            if dsl is None:
                return None

            canvas = Canvas(dsl, tenant_id)
            self._canvases[canvas_id] = canvas
            return canvas

    def remove_canvas(self, canvas_id: str):
        """
        移除指定的 Canvas 实例

        Args:
            canvas_id: Canvas 实例的唯一标识符
        """
        with self._lock:
            if canvas_id in self._canvases:
                del self._canvases[canvas_id]

    def clear_inactive_canvases(self, timeout: int = 3600):
        """
        清理不活跃的 Canvas 实例

        Args:
            timeout: 超时时间（秒），默认1小时
        """
        # TODO: 实现清理逻辑，可以基于最后访问时间等

        pass


# 创建全局 Canvas 管理器实例
canvas_manager = CanvasManager()