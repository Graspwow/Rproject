import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class TaskStatus:
    """
    @param current_step：当前执行步骤名称
    @param last_report_time：最后状态上报时间戳
    @param is_running：任务是否正在运行
    @param _lock：线程锁，保证状态修改的原子性
    """
    current_step: str = "未开始"
    last_report_time: float = field(default_factory=time.time)
    is_running: bool = False
    _lock: threading.Lock = field(default_factory=threading.Lock)


class TaskReporter:
    def __init__(self, task_id: str, report_interval: int = 5):
        self.task_id = task_id
        self.report_interval = report_interval
        self.status = TaskStatus()
        self.heartbeat_thread: Optional[threading.Thread] = None
        self.stop_event = threading.Event()

    def _send_report(self):
        """实际的状态上报方法（需根据业务实现）"""
        print(
            f"[上报] {self.task_id},时间间隔{time.time() - self.status.last_report_time} | 步骤: {self.status.current_step} | 活跃: {self.status.is_running}")

    def _heartbeat_loop(self):
        """心跳线程主循环"""
        while not self.stop_event.wait(self.report_interval):
            with self.status._lock:
                if not self.status.is_running:
                    break
                self._send_report()

    def update_step(self, step_name: str):
        """更新执行步骤"""
        with self.status._lock:
            self.status.current_step = step_name
            self.status.last_report_time = time.time()
            self._send_report()  # 立即上报关键步骤变化

    @contextmanager
    def task_context(self):
        """上下文管理器用于异常处理"""
        try:
            with self.status._lock:
                self.status.is_running = True
            self.heartbeat_thread = threading.Thread(
                target=self._heartbeat_loop, daemon=True)
            self.heartbeat_thread.start()
            yield self
        except Exception as e:
            with self.status._lock:
                self.status.current_step = f"异常: {str(e)}"
            self._send_report()
            raise
        finally:
            self.stop_event.set()
            with self.status._lock:
                self.status.is_running = False
            if self.heartbeat_thread:
                self.heartbeat_thread.join(timeout=2)


# 使用示例
def long_running_task():
    reporter = TaskReporter("task_123", report_interval=3)

    with reporter.task_context():
        time.sleep(100)
        reporter.update_step("初始化")
        time.sleep(100)

        reporter.update_step("数据处理")
        time.sleep(80)  # 模拟长时间操作

        reporter.update_step("结果保存")
        time.sleep(42)

        reporter.update_step("完成")


if __name__ == "__main__":
    long_running_task()
