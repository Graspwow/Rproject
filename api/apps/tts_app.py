#
#  Copyright 2024 The InfiniFlow Authors. All Rights Reserved.
#
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
#

from flask import request, Response

from api.utils import get_base_config
from api.utils.api_utils import validate_request, server_error_response
from rag.llm import TTSModel
from check_license import license_required


@manager.route('/generate_speech', methods=['POST'])
@validate_request("text", "voice")
@license_required
def change_status():
    req = request.json
    text = req["text"]
    tts_model = get_base_config("tts_model")
    base_url = tts_model["base_url"]
    uri = tts_model["uri"]
    voice = req["voice"]
    key = req.get("key", "key")
    model_name = req.get("model_name", "default")
    # 如果提示配置中启用了 TTS，初始化 TTS 模型
    tts_mdl = TTSModel['CosyVoiceTTS'](key, model_name=model_name, base_url=base_url, uri=uri)
    # 调用 TTS 服务生成 wav 文件
    try:
        return Response(tts_mdl.tts(text, voice, stream=False), mimetype='audio/wav')
    except Exception as e:
        return server_error_response(e)
