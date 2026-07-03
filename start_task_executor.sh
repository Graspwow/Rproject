#!/bin/sh

# 获取脚本所在目录（兼容sh的写法）
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)

echo "项目根路径为: $SCRIPT_DIR"

# 定义任务执行器脚本名称
TASK_EXECUTOR="${SCRIPT_DIR}/rag/svr/task_executor.py"
LOG_DIR="$SCRIPT_DIR/logs/executor"
LOG_PATH="$LOG_DIR/task_executor.log"

# 定义GPU列表（用空格分隔）
GPUS_LIST="3 2"  # 改为空格分隔
NUM_GPUS=$(echo "$GPUS_LIST" | wc -w)  # 计算GPU数量

echo "可用GPU列表: $GPUS_LIST"
echo "GPU数量: $NUM_GPUS"
echo "日志目录: $LOG_DIR"

# 设置环境变量
export PYTHONPATH="$SCRIPT_DIR:$PYTHONPATH"
export TASK_LOG_PATH="$LOG_PATH"

# 创建日志目录
mkdir -p "$LOG_DIR" || { echo "无法创建日志目录: $LOG_DIR"; exit 1; }

# 终止已有进程
PIDS=$(pgrep -f "$TASK_EXECUTOR")
if [ -n "$PIDS" ]; then
    echo "终止已有进程..."
    echo "$PIDS" | xargs kill -9
    sleep 2
fi

# 工作进程数
WORKER_COUNT=20
echo "正在启动 $WORKER_COUNT 个任务进程..."

# 保存PID文件
PID_FILE="${SCRIPT_DIR}/running_pids.txt"
: > "$PID_FILE"  # 清空文件

# 启动工作进程
i=1
while [ "$i" -le "$WORKER_COUNT" ]; do
    # 计算当前GPU索引（从1开始）
    idx=$(( (i - 1) % NUM_GPUS + 1 ))

    # 提取对应GPU编号
    gpu=$(echo "$GPUS_LIST" | cut -d ' ' -f "$idx")

    echo "启动进程 $i (GPU $gpu)"

    # 启动进程（兼容sh的nohup写法）
    CUDA_VISIBLE_DEVICES=$gpu nohup python "$TASK_EXECUTOR" >> "$LOG_PATH" 2>&1 &
    echo $! >> "$PID_FILE"

    sleep 0.2
    i=$((i + 1))
done

echo "所有进程启动成功"
echo "进程ID存储在 ${PID_FILE}"