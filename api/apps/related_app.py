import re

from flask import request

from api.db import LLMType
from api.utils.api_utils import get_json_result
from api.db.services.llm_service import LLMBundle
from check_license import license_required
from api.utils import get_base_config


model_config = get_base_config("llm_model", {})
model=model_config.get("default_model", 'Qwen2.5-32B-Instruct-GPTQ-Int8')

@manager.route('/related_questions', methods=['POST'])
@license_required
def related_app_list():
    req = request.json
    question = req["question"]

    if req.get("probe_system", "") != "":
        prompt = "</no think>" +  req["probe_system"]
    else:
        prompt = """
            </no think>
            Objective: To generate search terms related to the user's search keywords, helping users find more valuable information.
            Instructions:
             - Based on the keywords provided by the user, generate 5-10 related search terms.
             - Each search term should be directly or indirectly related to the keyword, guiding the user to find more valuable information.
             - Use common, general terms as much as possible, avoiding obscure words or technical jargon.
             - Keep the term length between 2-10 words, concise and clear.
             - DO NOT translate, use the language of the original keywords.

            ### Example:
            Keywords: Chinese football
            Related search terms:
            1. Current status of Chinese football
            2. Reform of Chinese football
            3. Youth training of Chinese football
            4. Chinese football in the Asian Cup
            5. Chinese football in the World Cup

            Reason:
             - When searching, users often only use one or two keywords, making it difficult to fully express their information needs.
             - Generating related search terms can help users dig deeper into relevant information and improve search efficiency. 
             - At the same time, related terms can also help search engines better understand user needs and return more accurate search results.

            """

    chat_mdl = LLMBundle(1, LLMType.CHAT, model)

    ans = chat_mdl.chat(prompt, [{"role": "user", "content": f"""
                Keywords: {question}
                Related search terms:
                    """}], {"temperature": 0.9})

    search_terms = [re.sub(r"^[0-9]\. ", "", a) for a in ans.split("\n") if re.match(r"^[0-9]\. ", a)]

    return get_json_result(data=search_terms[:3])


