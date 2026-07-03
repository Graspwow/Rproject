#!/bin/bash

# 配置文件路径
CONFIG_FILE="/ragflow/conf/service_conf.yaml"
TEMPLATE_FILE="/ragflow/conf/service_conf.yaml.template"

# 删除旧的配置文件
rm -f "$CONFIG_FILE"

# 替换环境变量并生成新的配置文件
while IFS= read -r line || [[ -n "$line" ]]; do
    eval "echo \"$line\"" >> "$CONFIG_FILE"
done < "$TEMPLATE_FILE"

# 取消 HTTP 代理
unset http_proxy https_proxy no_proxy HTTP_PROXY HTTPS_PROXY NO_PROXY

# 设置库路径
export LD_LIBRARY_PATH=/usr/lib/x86_64-linux-gnu/

# 设置 Python 变量
PY=python3
WORKER_COUNT=${WS:-1}  # 使用默认值 1

# 启动任务执行器的函数
function task_exe() {
    while true; do
        $PY rag/svr/task_executor.py "$1"
    done
}

# 启动工作线程
for ((i=0; i<WORKER_COUNT; i++)); do
    task_exe "$i" &
done

# 启动 API 服务器
while true; do
    $PY api/ragflow_server.py
done

wait