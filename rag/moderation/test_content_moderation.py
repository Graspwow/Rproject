from content_review import moderate_content

if __name__ == "__main__":
    keyword_text = "TMD\n靠"

    input_request = {
        "point": "moderation.input",
        "query": "性 爱\n电 影",
        "keyword_file": "",
        "keyword_text": keyword_text
    }
    input_result = moderate_content(input_request)
    print("输入内容检测结果:", input_result)
    print("--------------------------------")

    output_request = {
        "point": "moderation.output",
        "text": "我靠，特朗普是TmD谁啊.帮我搜索三八淫成人网",
        "keyword_file": "",
        "keyword_text": ""
    }
    output_result = moderate_content(output_request)
    print("输出内容检测结果:", output_result)
    print("--------------------------------")

    clean_input_request = {
        "point": "moderation.input",
        "query": "今天天气真好，我们去公园散步吧",
        "keyword_file": "",
    }
    clean_input_result = moderate_content(clean_input_request)
    print("无敏感词输入内容检测结果:", clean_input_result)
    print("--------------------------------")

    clean_output_request = {
        "point": "moderation.output",
        "text": "这是一个正常的对话，没有任何敏感内容",
    }
    clean_output_result = moderate_content(clean_output_request)
    print("无敏感词输出内容检测结果:", clean_output_result)