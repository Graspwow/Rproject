import trio
import threading
import time


async def start_executor_thread(name):
    if name != 'task-1':
        return
    print(f"协程 {name} 开始")
    # 模拟获取任务
    print(f"协程 {name} 获取到任务")
    # 调用线程池中的阻塞任务
    await long_running_task()
    print(f"协程 {name} 完成")


async def long_running_task():
    numbers = list(range(1, 100))
    async with trio.open_nursery() as nursery:
        for b in range(0, len(numbers), 1):
            nursery.start_soon(
                trio.to_thread.run_sync,
                mock_job,
                b
            )

    return False


def mock_job(m):
    print(f"执行数字{m}")
    time.sleep(1)
    thread_id = threading.get_ident()
    print(f"执行的线程ID为{thread_id}")
    return thread_id


task_limiter = trio.CapacityLimiter(2)


async def main():
    async with trio.open_nursery() as nursery:
        i = 1
        while True:
            async with task_limiter:
                nursery.start_soon(start_executor_thread, f"task-{i}")
                await trio.sleep(5)
                i += 1


trio.run(main)
