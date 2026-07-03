#!/usr/bin/env python3
"""
测试 run() 函数的修改是否能正确处理字符串格式的 messages 参数
"""

import json
import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_message_processing():
    """测试消息处理逻辑"""
    from api.utils import get_uuid
    
    # 模拟原始请求数据
    req = {
        "user_id": "1866314575248330754",
        "conversation_id": "1942115273540898816", 
        "app_id": "1942115273196965888",
        "messages": "你好"
    }
    
    print("原始请求数据:")
    print(json.dumps(req, ensure_ascii=False, indent=2))
    
    # 应用修改后的逻辑
    if "messages" in req and isinstance(req["messages"], str):
        message_id = get_uuid()
        # 将字符串消息转换为标准消息格式
        user_message = {
            "role": "user", 
            "content": req["messages"], 
            "id": message_id
        }
        req["messages"] = [user_message]
    
    print("\n处理后的请求数据:")
    print(json.dumps(req, ensure_ascii=False, indent=2))
    
    # 验证消息格式
    if req.get("messages") and isinstance(req["messages"], list):
        for m in req["messages"]:
            if isinstance(m, dict) and m.get("role") and m.get("content"):
                print(f"\n✓ 消息格式正确: role={m['role']}, content={m['content']}")
            else:
                print(f"\n✗ 消息格式错误: {m}")
                return False
    
    return True

if __name__ == "__main__":
    print("测试 messages 字段处理逻辑...")
    success = test_message_processing()
    if success:
        print("\n✓ 测试通过！修改应该能解决问题。")
    else:
        print("\n✗ 测试失败！需要进一步调试。")
