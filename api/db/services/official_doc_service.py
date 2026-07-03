import logging
import concurrent.futures
import threading
from rag.svr import requests_server
from typing import Any,Dict, List,Generator

from api.utils import get_base_config
import text_check.chainlink_corrector as chainlink_corrector
from text_check.processor.v2.text_processor import TextProcessor
from text_check.processor.v3.text_processor import TextProcessor
from text_check.text_align.hybrid_text_aligner import HybridTextAligner
from text_check.text_align.text_aligner import TextAligner


# Constants
THINK_TAG = "<think>"
NO_THINK_TAG = "<nothink>"




model_config = get_base_config("llm_model", {})

model=model_config.get("default_model", 'qwen3-235b-a22B-Instruct-2507')


class TaskManager:
    """任务管理器，用于管理校对任务和取消标志"""
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._tasks = {}
        return cls._instance
    
    def create_task(self, task_id: str):
        """创建新任务"""
        with self._lock:
            self._tasks[task_id] = {
                'cancelled': False,
                'executor': None
            }
    
    def cancel_task(self, task_id: str):
        """取消任务"""
        with self._lock:
            if task_id in self._tasks:
                self._tasks[task_id]['cancelled'] = True
                executor = self._tasks[task_id].get('executor')
                if executor:
                    executor.shutdown(wait=False, cancel_futures=True)
                return True
            return False
    
    def is_cancelled(self, task_id: str) -> bool:
        """检查任务是否被取消"""
        with self._lock:
            return self._tasks.get(task_id, {}).get('cancelled', False)
    
    def set_executor(self, task_id: str, executor):
        """设置任务的执行器"""
        with self._lock:
            if task_id in self._tasks:
                self._tasks[task_id]['executor'] = executor
    
    def remove_task(self, task_id: str):
        """移除任务"""
        with self._lock:
            self._tasks.pop(task_id, None)


class OfficialDocService:
    """Official document processing service."""
    
    @classmethod
    def get_plan_by_id(cls, plan_id: str) -> List[str]:
        result = []
        """Get plan by ID with validation."""
        if not plan_id:
            raise ValueError("方案id不能为空")
        
        plan = requests_server.get_plan_by_id(plan_id)
        if not plan:
            raise ValueError("方案不存在")

        def find_deepest_checked_nodes(config_list):
            for config in config_list:
                if config.get("checked", False):
                    children = config.get("children", [])
                    if children:
                        find_deepest_checked_nodes(children)
                    else:
                        result.append(config.get("dicName", ""))
                else:
                    children = config.get("children", [])
                    if children:
                        find_deepest_checked_nodes(children)

        find_deepest_checked_nodes(plan.get("configJson", []))
        
        return result


    @classmethod
    def execute_check_v3(cls, plan_id: str, input_data: List[Dict], task_id: str = None, **kwargs) -> Generator[Dict[str, Any], None, None]:
        """
        Execute document validation check.
        
        Args:
            plan_id: Plan ID
            input_data: Input document JSON
            task_id: Task ID for cancellation support
            **kwargs: Additional arguments
        
        Returns:
            Validation results with corrections
        异常统一在api层处理
        """
        task_manager = TaskManager()
        
        # 如果提供了task_id，创建任务
        if task_id:
            task_manager.create_task(task_id)
        
        # 获取最大线程数，默认为4
        max_workers = kwargs.get('max_workers', 4)
        # 预处理节点信息
        text_processor = TextProcessor()
        nodes = text_processor.extract_text_and_positions(doc_array = input_data)
        if not nodes:
            logging.info("没有找到需要处理的节点")
            yield {"error_list": []}
            if task_id:
                task_manager.remove_task(task_id)
            return
        logging.info(f"开始处理 {len(nodes)} 个节点，使用 {max_workers} 个线程")

        # 获取到校验方案
        plan_list = cls.get_plan_by_id(plan_id)
        if not plan_list:
            logging.info("异常的校验方案!")
            yield {"error_list": []}
            if task_id:
                task_manager.remove_task(task_id)
            return 

        def process_single_node(node: Dict) -> Dict[str, Any]:
            """
            处理单个节点的校验任务
            
            Args:
                node: 节点数据
                
            Returns:
                校验结果
            """
            try:
                text_content_with_mark = node.get('text_content_with_mark')
                if not text_content_with_mark:
                    return {"node_index": node.get('node_index'), "error_list": [], "status": "skipped"}
                if task_id and task_manager and task_manager.is_cancelled(task_id):
                    logging.info(f"任务{task_id}已被取消，跳过节点{node.get('node_index')}")
                    return {"node_index": node.get('node_index'), "error_list": [], "status": "cancelled"}
                # 执行文本校验
                result = chainlink_corrector.validate_text(text_content_with_mark, categories=plan_list)
                if task_id and task_manager and task_manager.is_cancelled(task_id):
                    logging.info(f"任务{task_id}已被取消，跳过节点{node.get('node_index')}")
                    return {"node_index": node.get('node_index'), "error_list": [], "status": "cancelled"}
                node_index = node.get('node_index')
                # 记录统计信息
                logging.info(f" 段落{node_index}验证统计:")
                logging.info(f" 段落{node_index}文本长度: {len(result.text)} 字符")
                logging.info(f" 段落{node_index}检查类别: {', '.join(result.categories)}")
                logging.info(f" 段落{node_index}发现错误: {result.error_count} 个")
                logging.info(f" 段落{node_index}处理时间: {result.duration:.1f} 秒")
                
                errors = None
                if result and result.errors:
                    # 过滤掉空建议，空原文；建议和原文一致的幻觉列表
                    errors = [error for error in result.errors if error.suggestion and error.text and error.suggestion != error.text]
            
                    # 文本对齐处理
                    text_aligner = TextAligner()
                    text_content = node.get('text_content')
                    text_aligner.align_extractions(errors, text_content)
                    errors = text_processor.format_pos_by_para(errors=errors, node=node)
                
                return {
                    "node_index": node_index,
                    "error_list": errors,
                    "status": "completed",
                    "error_count": result.error_count if result else 0,
                    "duration": result.duration if result else 0
                }
                
            except Exception as e:
                logging.error(f"处理节点{node.get('node_index', 'unknown')}时发生错误: {str(e)}")
                return {
                    "node_index": node.get('node_index'),
                    "error_list": [],
                    "status": "error",
                    "error": str(e)
                }

        # 使用ThreadPoolExecutor进行多线程处理
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            # 保存executor到task_manager以便取消
            if task_id:
                task_manager.set_executor(task_id, executor)
            
            # 提交任务
            future_to_node = {executor.submit(process_single_node,node):node for node in nodes}
            # 收集结果并yield
            completed_count = 0
            total_count = len(nodes)
            # 等待任务完成，并返回生成器
            for future in concurrent.futures.as_completed(future_to_node):
                # 检查是否被取消
                if task_id and task_manager.is_cancelled(task_id):
                    logging.info(f"任务 {task_id} 已被取消")
                    yield {"error_list": [], "cancelled": True}
                    break
                
                try:
                    # 获取任务结果
                    result = future.result()
                    completed_count += 1 
                    logging.info(f"节点 {result['node_index']} 处理完成 ({completed_count}/{total_count})")
                    # 立即yield结果
                    yield {"error_list": result["error_list"]}
                except Exception as e:
                    logging.error(f"获取任务结果时发生错误: {str(e)}")
                    yield {"error_list": []}

        logging.info('所有节点校验完成!')
        # 最后的结束标记
        yield {"error_list": []}  
        
        # 清理任务
        if task_id:
            task_manager.remove_task(task_id)

    
    