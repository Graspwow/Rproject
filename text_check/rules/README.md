# Chainlink Corrector 规则库

## 📁 规则文件结构

### 当前规则文件

- **`document_content.json`** - 公文内容校验规则 (191条规则，47种错误类型)
  - 语法逻辑不规范
  - 语言表述不准确  
  - 词语错误（地名、机构名称、职务等）
  - 标点符号错误
  - 文字错误（错别字、异体字等）
  - 数字和单位错误

### 未来扩展规则文件

- **`document_format.json`** - 公文格式校验规则 (待扩展)
  - 标题格式
  - 正文格式
  - 落款格式
  - 印章位置等

- **`writing_rules.json`** - 行文规则校验 (待扩展)
  - 行文逻辑
  - 段落结构
  - 表述规范
  - 用词准确性等

- **`others.json`** - 其他校验规则 (待扩展)
  - 特殊场景规则
  - 自定义规则
  - 临时规则等

## 🔧 规则文件格式

每个规则文件都是JSON数组，包含以下字段：

```json
[
  {
    "extraction_class": "错误类型",
    "extraction_text": "错误示例文本",
    "error_group": "错误组别",
    "error_label": "错误标签", 
    "explanation": "错误解释",
    "correction_text": "修正建议",
    "description": "详细描述"
  }
]
```

## 📈 扩展指南

### 添加新规则类型

1. 创建新的JSON文件（如 `new_type.json`）
2. 按照标准格式添加规则
3. 更新 `chainlink_corrector/utils.py` 中的 `load_rules` 函数
4. 测试新规则的有效性

### 规则文件命名规范

- 使用小写字母和下划线
- 文件名应清楚表达规则类型
- 保持与功能模块的对应关系

## 🎯 当前状态

- ✅ **document_content.json** - 完整的191条公文内容规则
- 🚧 **document_format.json** - 占位文件，待扩展
- 🚧 **writing_rules.json** - 占位文件，待扩展  
- 🚧 **others.json** - 占位文件，待扩展

---

**注意：** 当前系统默认加载 `document_content.json`，未来可以扩展为加载多个规则文件。
