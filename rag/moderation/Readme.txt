敏感内容审查
用于审查应用户输入的内容和 LLM 输出的内容，分为两个审查类型。
1、moderation.input：用户输入的内容审查
2、moderation.output：LLM 输出的内容审查
moderation.input
当开启内容审查>审查输入内容时，给函数接口发送下列请求：
请求格式：
{
"point": "moderation.input", 	//固定为 moderation.input
"query": string | null 		 // 终端用户当前对话输入内容
“keyword_file”: //可选，附加敏感词文件路径
“keyword_text”: // 可选，附加敏感词文本（每行一个）
}

返回：
输入内容有敏感词:
    {
        "flagged": True,
        "preset_response": "抱歉，您的问题包含敏感内容。"
}

  输入内容无敏感词:
    {
        "flagged": False
	 “queried”: query
    }
moderation.output
当开启内容审查>审查输出内容时，给函数接口发送下列请求：：
请求格式：
{
        "point": "moderation.output",
        "text": "待检测的大模型输出文本",
        "keyword_file": //可选，附加敏感词文件路径
        "keyword_text": // 可选，附加敏感词文本（每行一个）
    }

返回：
输出内容有敏感词：
    {
        "flagged": True,
        "text": "敏感词被*替换后的文本" }
   输出内容无敏感词：
    {
        "flagged": False，
"text" : text
    }


