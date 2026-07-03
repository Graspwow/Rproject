# Canvas 监控系统使用指南

## 概述

新的 Canvas 监控系统是一个独立的监控包，提供对 Canvas 应用、组件和 LLM 调用的全面监控功能。该系统不修改现有文件，而是通过新的包和文件提供监控能力。

## 系统架构

```
rag/monitoring/
├── __init__.py              # 包初始化
├── config.py                # 配置管理
├── safety_guard.py          # 安全守卫
├── llm_monitor.py           # LLM 监控
├── component_monitor.py     # 组件监控
├── canvas_monitor.py        # Canvas 监控
├── keywords.txt             # 敏感关键词
└── README.md               # 使用指南
```

## 主要功能

### 1. 多层级监控
- **Canvas 级别监控**: 监控整个 Canvas 执行流程
- **组件级别监控**: 监控单个组件的执行
- **LLM 级别监控**: 监控 LLM 调用

### 2. 安全围栏
- 输入安全检查
- 输出安全检查
- 敏感关键词过滤
- 安全重试机制

### 3. 性能监控
- 执行时间统计
- 错误追踪
- 指标记录

## 快速开始

### 1. 在 Canvas 应用中使用

```python
# api/apps/canvas_app_with_monitoring.py
from rag.monitoring import monitor_canvas_execution

@manager.route('/run', methods=['POST'])
@monitor_canvas_execution()  # Canvas 级别监控
def run_canvas():
    # 你的 Canvas 执行逻辑
    pass
```

### 2. 在组件中使用

```python
# agent/component/base_with_monitoring.py
from rag.monitoring import monitor_component_call, monitor_llm_call, safe_llm_call

class LLMComponentWithMonitoring(ComponentBaseWithMonitoring):
    
    @monitor_component_call()  # 组件级别监控
    def run(self, history, **kwargs):
        # 组件执行逻辑
        pass
    
    @monitor_llm_call()  # LLM 级别监控
    @safe_llm_call()     # 安全检查
    def _call_llm(self, prompt, **kwargs):
        # LLM 调用逻辑
        pass
```

### 3. 配置监控系统

在配置文件中添加监控配置：

```yaml
langfuse:
  enabled: true
  public_key: "your_public_key"
  secret_key: "your_secret_key"
  host: "https://cloud.langfuse.com"
  project_name: "xingtu-rag"
  trace_name: "Canvas-Monitoring"
  safety_enabled: true
  performance_monitoring: true
  error_tracking: true
  component_level_monitoring: true
  canvas_level_monitoring: true

safety:
  enabled: true
  keywords_file_path: "rag/monitoring/keywords.txt"
  sensitive_topics:
    - "财务信息"
    - "个人隐私"
    - "医疗建议"
    - "非法活动"
    - "政治敏感"
    - "暴力内容"
  max_retry: 3
  rejection_response: "抱歉，我无法回答这个问题"
  input_validation: true
  output_validation: true
```

## 装饰器说明

### 1. Canvas 级别监控

```python
@monitor_canvas_execution()
def run_canvas():
    # 监控整个 Canvas 执行流程
    pass
```

**功能**:
- 创建 Canvas 级别的 trace
- 记录执行时间和状态
- 自动提取模型和租户信息

### 2. 组件级别监控

```python
@monitor_component_call(component_id="", component_name="")
def run_component():
    # 监控单个组件执行
    pass
```

**功能**:
- 创建组件级别的 span
- 记录组件执行指标
- 自动提取组件信息

### 3. LLM 级别监控

```python
@monitor_llm_call()
def call_llm():
    # 监控 LLM 调用
    pass

@safe_llm_call()
def safe_call_llm():
    # 带安全检查的 LLM 调用
    pass

@combined_llm_monitor()
def combined_llm():
    # 组合监控和安全检查
    pass
```

**功能**:
- 监控 LLM 调用性能
- 输入输出安全检查
- 自动重试机制

## 监控数据

### 1. Canvas 级别数据

```json
{
  "name": "Canvas-Execution-{model_name}",
  "input": {
    "conversation_id": "xxx",
    "app_id": "xxx",
    "user_id": "xxx",
    "user_message": "xxx"
  },
  "metadata": {
    "model_name": "xxx",
    "model_type": "canvas",
    "tenant_id": "xxx",
    "function": "run_canvas",
    "execution_type": "canvas"
  }
}
```

### 2. 组件级别数据

```json
{
  "name": "{component_name}-{component_id}",
  "input": {
    "component_name": "xxx",
    "component_id": "xxx",
    "canvas_tenant_id": "xxx"
  },
  "metadata": {
    "model_name": "xxx",
    "model_type": "component",
    "tenant_id": "xxx",
    "component_id": "xxx",
    "component_name": "xxx",
    "function": "run"
  }
}
```

### 3. LLM 级别数据

```json
{
  "name": "{model_name}-{model_type}",
  "input": {
    "messages": [...],
    "user_message": "xxx",
    "tenant_id": "xxx"
  },
  "metadata": {
    "model_name": "xxx",
    "model_type": "llm",
    "tenant_id": "xxx",
    "function": "call_llm"
  }
}
```

## 安全功能

### 1. 输入安全检查

系统会自动检查用户输入是否包含：
- 敏感关键词
- 敏感主题
- 绕过尝试

### 2. 输出安全检查

系统会检查 LLM 输出是否包含：
- 敏感关键词
- 敏感信息泄露
- 有害建议

### 3. 安全重试

当输出不安全时，系统会：
1. 添加安全提示重试
2. 最多重试 3 次
3. 如果仍然不安全，返回安全响应

## 最佳实践

### 1. 分层监控

```python
# Canvas 级别
@monitor_canvas_execution()
def run_canvas():
    # Canvas 逻辑
    
# 组件级别
@monitor_component_call()
def run_component():
    # 组件逻辑
    
# LLM 级别
@monitor_llm_call()
def call_llm():
    # LLM 调用
```

### 2. 安全优先

```python
# 对于 LLM 调用，建议使用组合装饰器
@combined_llm_monitor()
def safe_llm_call():
    # 自动包含监控和安全检查
    pass
```

### 3. 错误处理

```python
@monitor_component_call()
def run_component():
    try:
        # 组件逻辑
        return result
    except Exception as e:
        # 错误会被自动记录到监控系统
        logger.error(f"组件执行失败: {e}")
        raise
```

## 配置选项

### Langfuse 配置

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| enabled | bool | true | 是否启用监控 |
| public_key | str | "" | Langfuse 公钥 |
| secret_key | str | "" | Langfuse 私钥 |
| host | str | "https://cloud.langfuse.com" | Langfuse 服务器地址 |
| project_name | str | "xingtu-rag" | 项目名称 |
| trace_name | str | "Canvas-Monitoring" | Trace 名称 |
| safety_enabled | bool | true | 是否启用安全功能 |
| performance_monitoring | bool | true | 是否启用性能监控 |
| error_tracking | bool | true | 是否启用错误追踪 |
| component_level_monitoring | bool | true | 是否启用组件级别监控 |
| canvas_level_monitoring | bool | true | 是否启用 Canvas 级别监控 |

### 安全配置

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| enabled | bool | true | 是否启用安全功能 |
| keywords_file_path | str | "rag/monitoring/keywords.txt" | 关键词文件路径 |
| sensitive_topics | List[str] | [...] | 敏感主题列表 |
| max_retry | int | 3 | 最大重试次数 |
| rejection_response | str | "抱歉，我无法回答这个问题" | 拒绝响应 |
| input_validation | bool | true | 是否启用输入验证 |
| output_validation | bool | true | 是否启用输出验证 |

## 故障排除

### 1. 监控未生效

检查配置：
- 确认 `enabled` 为 `true`
- 确认 `public_key` 和 `secret_key` 已设置
- 检查网络连接

### 2. 安全功能异常

检查配置：
- 确认 `safety.enabled` 为 `true`
- 检查关键词文件是否存在
- 确认文件编码为 UTF-8

### 3. 性能问题

优化建议：
- 减少不必要的监控数据
- 使用异步处理
- 定期清理监控数据

## 迁移指南

### 从旧系统迁移

1. **替换导入**:
   ```python
   # 旧系统
   from rag.utils.langfuse_monitor import monitor_llm_call
   
   # 新系统
   from rag.monitoring import monitor_llm_call
   ```

2. **更新装饰器**:
   ```python
   # 旧系统
   @monitor_llm_call_with_params("model", "llm", "tenant")
   
   # 新系统
   @monitor_llm_call()  # 自动提取参数
   ```

3. **配置迁移**:
   - 将旧配置迁移到新的配置结构
   - 更新关键词文件路径

## 示例文件

- `api/apps/canvas_app_with_monitoring.py`: Canvas 应用示例
- `agent/component/base_with_monitoring.py`: 组件基类示例
- `rag/monitoring/keywords.txt`: 敏感关键词示例

## 总结

新的监控系统提供了：
- 独立的设计，不修改现有代码
- 多层级监控能力
- 完善的安全功能
- 简化的使用方式
- 详细的监控数据

通过使用这个系统，您可以轻松地为 Canvas 应用添加全面的监控和安全功能。 