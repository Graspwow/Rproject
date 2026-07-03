import time
from concurrent.futures import ThreadPoolExecutor


# 任务处理函数
def task(task_id):
    print(f"Task {task_id} started")
    time.sleep(10)  # 模拟任务执行的延时
    print(f"Task {task_id} completed")
    return task_id  # 可以返回一些结果


# 启动线程池，每次执行两个任务，等待其中一个完成再添加新的任务
def start_thread_pool():
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = []  # 存储正在执行的任务的 Future 对象
        task_id = 1

        while True:
            # 等待任意一个任务完成
            if len(futures) == 2:
                # 等待第一个任务完成
                completed_future = futures.pop(0)
                completed_future.result()  # 阻塞直到任务完成

            # 提交新任务
            future = executor.submit(task, task_id)
            futures.append(future)
            print(f"Submitted task {task_id}")
            task_id += 1
            time.sleep(1)  # 模拟任务的提交间隔


if __name__ == "__main__":
    start_thread_pool()
