#!/bin/bash  # 确保这里明确使用bash

SCRIPT_DIR=$(dirname "$(realpath "$0")")
echo "项目根路径为: $SCRIPT_DIR"

TASK_EXECUTOR="${SCRIPT_DIR}/rag/svr/task_executor.py"
LOG_DIR="$SCRIPT_DIR/logs/executor"
LOG_PATH="$LOG_DIR/task_executor.log"

GPUS_LIST="3,2"
IFS=',' read -ra GPUS <<< "$GPUS_LIST"
NUM_GPUS=${#GPUS[@]}

echo "可用GPU列表: ${GPUS[*]}"
echo "GPU数量: $NUM_GPUS"
echo "日志目录: $LOG_DIR"

export PYTHONPATH=$SCRIPT_DIR:$PYTHONPATH
export TASK_LOG_PATH="$LOG_PATH"

mkdir -p "$LOG_DIR" || { echo "无法创建日志目录: $LOG_DIR"; exit 1; }

PIDS=$(pgrep -f "$TASK_EXECUTOR")
if [ -n "$PIDS" ]; then
    echo "终止已有进程...\n${PIDS}"
    kill -9 $PIDS
    sleep 2
fi

WORKER_COUNT=20
echo "正在启动 $WORKER_COUNT 个任务进程..."

PID_FILE="${SCRIPT_DIR}/running_pids.txt"
> "$PID_FILE"

for i in $(seq 1 $WORKER_COUNT); do
    idx=$(( (i-1) % NUM_GPUS ))
    gpu=${GPUS[idx]}
    echo "启动进程 $i (GPU $gpu)"
    CUDA_VISIBLE_DEVICES=$gpu nohup python "$TASK_EXECUTOR" >> "$LOG_PATH" 2>&1 &
    echo $! >> "$PID_FILE"
    sleep 0.2
done

echo "所有进程启动成功"
echo "进程ID存储在 ${PID_FILE}"