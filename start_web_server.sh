#!/bin/bash

# 取消 HTTP 代理
unset http_proxy https_proxy no_proxy HTTP_PROXY HTTPS_PROXY NO_PROXY

# 设置库路径
# export LD_LIBRARY_PATH=/usr/lib/x86_64-linux-gnu/

# 获取脚本所在的绝对路径
SCRIPT_DIR=$(dirname "$(realpath "$0")")

# 输出脚本目录以供调试
echo "Script directory: $SCRIPT_DIR"

# 定义任务执行器脚本的名称
WEB_EXECUTOR="${SCRIPT_DIR}/api/ragflow_server.py"
LOG_DIR="$SCRIPT_DIR/logs/web"  # 使用脚本所在目录的绝对路径构建日志目录的路径
LOG_PATH="$LOG_DIR/web_server.log"  # 构建日志文件的完整路径

# 输出日志目录以供调试
echo "Log directory: $LOG_DIR"

# 确保日志目录存在，如果不存在则创建它
if [ ! -d "$LOG_DIR" ]; then
    echo "Creating log directory: $LOG_DIR"
    mkdir -p "$LOG_DIR" || { echo "Failed to create log directory: $LOG_DIR"; exit 1; }
fi

# 获取当前运行的进程ID
PIDS=$(pgrep -f $WEB_EXECUTOR)
echo "old process ID is $PIDS"

if [ -n "$PIDS" ]; then
    echo "Killing existing processes..."
    kill -9 $PIDS
    sleep 2
fi

echo "Starting new process..."

# 将脚本所在目录的父目录添加到PYTHONPATH，并启动任务执行器
export PYTHONPATH=$SCRIPT_DIR:$PYTHONPATH  # 使用脚本所在目录的绝对路径
export WEB_LOG_PATH="$LOG_PATH"

# 启动任务执行器，并让日志路径生效
/usr/bin/nohup python $WEB_EXECUTOR > "$WEB_LOG_PATH" 2>&1 &
echo "Detail message please see $WEB_LOG_PATH"