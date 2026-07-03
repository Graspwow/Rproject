import json
import os
import requests
from rag.jyj import use_gateway
from rag.jyj.session_manager import ApiAuthor


def _make_http_request(model, messages, stream=False, api_key=None, **gen_conf):
    """内部方法：处理HTTP请求的公共逻辑"""
    user_id = gen_conf.get("user_id", None)
    from rag.jyj import llm_monitor_app_id, llm_monitor_secret_key, base_url

    # 构建请求头
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}"
    }

    # 网关认证处理
    if use_gateway:
        api_author = ApiAuthor(
            appId=llm_monitor_app_id,
            secret_key=llm_monitor_secret_key,
            base_url=base_url
        )
        auth_headers = api_author.generate_auth_request_headers(user_id)
        headers.update(auth_headers)

    # 构建请求体
    payload = {
        "model": model,
        "messages": messages,
        "stream": stream
    }
    payload.update(gen_conf)

    # 发送请求
    timeout = int(os.environ.get('LM_TIMEOUT_SECONDS', 600))
    url_suffix = "/dx/v1/chat/completions" if use_gateway else "/chat/completions"

    response = requests.post(
        f"{base_url}{url_suffix}",
        headers=headers,
        json=payload,
        stream=stream,
        timeout=timeout,
        verify=False
    )

    # 检查状态码，如果不是200，捕获错误信息
    if response.status_code != 200:
        error_content = None
        try:
            # 尝试获取JSON格式的错误信息
            error_content = response.json()
            error_content = json.dumps(error_content, ensure_ascii=False)
        except (json.JSONDecodeError, ValueError):
            # 如果没有JSON，尝试获取文本内容
            try:
                error_content = response.text
            except Exception:
                # 如果都获取不到，使用状态码和原因
                error_content = f"HTTP {response.status_code}: {response.reason}"

        # 打印错误信息
        print(f"[HTTP错误] 状态码: {response.status_code}, URL: {base_url}{url_suffix}")
        print(f"[HTTP错误] 错误内容: {error_content}")

        # 返回包含错误信息的字典
        return {
            'is_error': True,
            'error_content': error_content,
            'status_code': response.status_code
        }
    
    return response


def http_chat_completion_stream(model, messages, api_key=None, **gen_conf):
    """HTTP方式调用聊天补全API（流式）"""
    try:
        response = _make_http_request(model, messages, True, api_key, **gen_conf)

        # 检查是否是错误响应
        if isinstance(response, dict) and response.get('is_error'):
            # 返回错误信息作为模型输出
            error_content = response.get('error_content', '未知错误')
            status_code = response.get('status_code', '未知')
            print(f"[流式请求错误] 状态码: {status_code}, 错误内容: {error_content}")
            mock_response = type('MockResponse', (), {
                'choices': [type('MockChoice', (), {
                    'delta': type('MockDelta', (), {
                        'content': f"[错误] {error_content}",
                        'reasoning_content': ''
                    }),
                    'finish_reason': 'stop'
                })]
            })()
            yield mock_response
            return

        for line in response.iter_lines():
            if line:
                line_text = line.decode('utf-8')
                if line_text.startswith('data: '):
                    data = line_text[6:]
                    if data == '[DONE]':
                        break
                    try:
                        chunk = json.loads(data)
                        mock_response = type('MockResponse', (), {
                            'choices': [type('MockChoice', (), {
                                'delta': type('MockDelta', (), {
                                    'content': chunk['choices'][0]['delta'].get('content', ''),
                                    'reasoning_content': chunk['choices'][0]['delta'].get('reasoning_content', '')
                                }),
                                'finish_reason': chunk['choices'][0].get('finish_reason')
                            })]
                        })()
                        yield mock_response
                    except json.JSONDecodeError:
                        continue
    except Exception as e:
        print(f"Stream request error: {e}")
        raise


def http_chat_completion(model, messages, api_key=None, **gen_conf):
    """HTTP方式调用聊天补全API（非流式）"""
    try:
        response = _make_http_request(model, messages, False, api_key, **gen_conf)

        # 检查是否是错误响应
        if isinstance(response, dict) and response.get('is_error'):
            # 返回错误信息作为模型输出
            error_content = response.get('error_content', '未知错误')
            status_code = response.get('status_code', '未知')
            print(f"[非流式请求错误] 状态码: {status_code}, 错误内容: {error_content}")
            mock_response = type('MockResponse', (), {
                'choices': [type('MockChoice', (), {
                    'message': type('MockMessage', (), {
                        'content': f"[错误] {error_content}"
                    }),
                    'finish_reason': 'stop'
                })],
                'usage': {}
            })()
            return mock_response
        
        result = response.json()

        mock_response = type('MockResponse', (), {
            'choices': [type('MockChoice', (), {
                'message': type('MockMessage', (), {
                    'content': result['choices'][0]['message']['content']
                }),
                'finish_reason': result['choices'][0].get('finish_reason')
            })],
            'usage': result.get('usage', {})
        })()
        return mock_response
    except Exception as e:
        print(f"Non-stream request error: {e}")
        raise


# 测试函数
def test_non_stream():
    try:
        print("Testing non-stream request...")
        from rag.jyj import sys_userId
        response = http_chat_completion(
            model="Qwen3-30B-A3B-Instruct-2507",
            messages=[{"role": "user", "content": "简单介绍一下你自己"}],
            user_id=sys_userId,
            api_key="sk-5aa5fdfc098954679a5b961a86c331cf"
        )
        print(f"Non-stream response: {response.choices[0].message.content}")
        return response
    except Exception as e:
        print(f"Non-stream error: {str(e)}")
        import traceback
        traceback.print_exc()


def test_stream():
    try:
        print("Starting to process stream...")
        from rag.jyj import sys_userId
        response_generator = http_chat_completion_stream(
            model="Qwen3-30B-A3B-Instruct-2507",
            messages=[{"role": "user", "content": "夸我长得帅"}],
            user_id=sys_userId,
            api_key="sk-5aa5fdfc098954679a5b961a86c331cf"
        )

        for response in response_generator:
            content = response.choices[0].delta.content
            if content:
                print(f"Received content: {content}")

    except Exception as e:
        print(f"Stream error: {str(e)}")
        import traceback
        traceback.print_exc()


if __name__ == '__main__':
    test_non_stream()
    # test_stream()