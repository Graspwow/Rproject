import time
import threading

class SnowflakeIDGenerator:
    def __init__(self, worker_id: int=1, datacenter_id: int=1, epoch: int = 1609459200000):
        """
        初始化参数
        :param worker_id: 工作节点ID (0-1023)
        :param datacenter_id: 数据中心ID (0-31)
        :param epoch: 起始时间戳 (默认: 2021-01-01 00:00:00)
        """
        self.worker_id = worker_id
        self.datacenter_id = datacenter_id
        self.epoch = epoch
        
        # 位分配配置
        self.worker_bits = 5
        self.datacenter_bits = 5
        self.sequence_bits = 12
        
        # 最大值计算
        self.max_worker = -1 ^ (-1 << self.worker_bits)
        self.max_datacenter = -1 ^ (-1 << self.datacenter_bits)
        self.sequence_mask = -1 ^ (-1 << self.sequence_bits)
        
        # 时间相关变量
        self.last_timestamp = -1
        self.sequence = 0
        self.lock = threading.Lock()

    def _current_timestamp(self) -> int:
        """获取当前时间戳（毫秒）"""
        return int(time.time() * 1000)

    def _wait_for_next_millisecond(self, last_ts: int) -> int:
        """等待下一毫秒"""
        ts = self._current_timestamp()
        while ts <= last_ts:
            ts = self._current_timestamp()
        return ts

    def generate_id(self) -> int:
        """生成唯一ID"""
        with self.lock:
            ts = self._current_timestamp()

            # 处理时钟回拨
            if ts < self.last_timestamp:
                raise RuntimeError(f"Clock moved backwards. Refusing to generate id for {self.last_timestamp - ts} ms")

            # 同一毫秒内序列号递增
            if ts == self.last_timestamp:
                self.sequence = (self.sequence + 1) & self.sequence_mask
                if self.sequence == 0:
                    ts = self._wait_for_next_millisecond(self.last_timestamp)
            else:
                self.sequence = 0

            # 更新最后时间戳
            self.last_timestamp = ts

            # 位移组合ID
            return ((ts - self.epoch) << (self.worker_bits + self.datacenter_bits)) | \
                   (self.datacenter_id << self.worker_bits) | \
                   (self.worker_id << self.sequence_bits) | \
                   self.sequence