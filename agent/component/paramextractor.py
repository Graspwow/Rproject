#
#  Author: Miao Zhang
#
import logging
import re
import json
from typing import Any, Optional, cast
from abc import ABC
from api.db import LLMType
from api.db.services.llm_service import LLMBundle
from agent.component import GenerateParam, Generate
import pandas as pd


class ParamExtractorParam(GenerateParam):
    """
    Define the ParamExtractor component parameters.
    """

    CHAT_GENERATE_JSON_USER_MESSAGE_TEMPLATE = """### Structure
    Here is the structure of the JSON object, you should always follow the structure.
    <structure>
    {structure}
    </structure>

    ### Text to be converted to JSON
    Inside <text></text> XML tags, there is a text that you should convert to a JSON object.
    <text>
    {text}
    </text>
    """

    CHAT_EXAMPLE = [
        {
            "user": {
                "query": "What is the weather today in SF?",
                "json": {
                    "type": "object",
                    "properties": {
                        "location": {
                            "type": "string",
                            "description": "The location to get the weather information",
                            "required": True,
                        }
                    },
                    "required": ["location"],
                },
            },
            "assistant": {
                "text": "I need to output a valid JSON object.",
                "json": {"location": "San Francisco"}
            },
        },
        {
            "user": {
                "query": "I want to eat some apple pie.",
                "json": {
                    "type": "object",
                    "properties": {
                        "food": {
                            "type": "string",
                            "description": "The food to eat",
                            "required": True
                        }
                    },
                    "required": ["food"],
                },
            },
            "assistant": {
                "text": "I need to output a valid JSON object.",
                "json": {"result": "apple pie"}
            },
        }
    ]

    CHAT_GENERATE_JSON_SYSTEM_MESSAGE_TEMPLATE = """
        ### Instructions:
            Some extra information are provided below, I should always follow the instructions as possible as I can.
            <instructions>
            {instruction}
            </instructions>

        ### Extract parameter Workflow
            I need to extract the following information from the input text. The <information to be extracted> tag specifies the 'type', 'description' and 'required' of the information to be extracted.
            <information to be extracted>
            {structure}
            </information to be extracted>

            Step 1: Carefully read the input and understand the structure of the expected output.
            Step 2: Extract relevant parameters from the provided text based on the name and description of object.
            Step 3: Structure the extracted parameters to JSON object as specified in <structure>.
            Step 4: Ensure that the JSON object is properly formatted and valid. The output should not contain any XML tags. Only the JSON object should be outputted.

        ### Memory
            Here is the chat histories between human and assistant, inside <histories></histories> XML tags.
            <histories>
            {history}
            </histories>

        ### Structure
            Here is the structure of the expected output, I should always follow the output structure.
            {{γγγ
              'variable1': 'relevant text extracted from input',
              'variable2': 'relevant text extracted from input',
            }}γγγ

        ### Input Text
            Inside <text></text> XML tags, there is a text that I should extract parameters and convert to a JSON object.
            <text>
            {text}
            </text>

        ### Answer(in language of user's question)
            I should always output a valid JSON object. Output nothing other than the JSON object.
            ```json
            """

    def __init__(self):
        super().__init__()
        self.llm_id = ""
        self.temperature = 0
        self.top_p = 0
        self.presence_penalty = 0
        self.frequency_penalty = 0
        self.prompt = ""
        self.max_tokens = 8192
        self.variables = {}
        self.instruction = ""
        self.parameters = []


    def check(self):
        """Validate the parameters."""
        super().check()
        self.check_decimal_float(self.temperature, "[Generate] Temperature")
        self.check_decimal_float(self.presence_penalty, "[Generate] Presence penalty")
        self.check_decimal_float(self.frequency_penalty, "[Generate] Frequency penalty")
        self.check_nonnegative_number(self.max_tokens, "[Generate] Max tokens")
        self.check_decimal_float(self.top_p, "[Generate] Top P")
        self.check_empty(self.llm_id, "[Generate] LLM")
        self.check_empty(self.variables, "[Variables] ParamExtractor examples")
        for key, value in self.variables.items():
            if not key:
                raise ValueError("[Variables] Variable Name can not be empty!")
            if not value.get("type"):
                raise ValueError(f"[Variables] Variable Type can not be empty!")
            if not value.get("description"):
                raise ValueError(f"[Variables] Variable Description can not be empty!")

    def get_parameter_json_schema(self) -> dict:
        """
        Get parameter json schema.

        Returns:
            dict: Parameter json schema
        """
        parameters = {
            "type": "object",
            "properties": {},
            "required": []
        }

        for var_name, var_props in self.variables.items():
            var_schema = {"description": var_props["description"]}

            if var_props["type"] in {"string", "select"}:
                var_schema["type"] = "string"
            elif var_props["type"].startswith("array"):
                var_schema["type"] = "array"
                nested_type = var_props["type"][6:-1]
                var_schema["items"] = {"type": nested_type}
            else:
                var_schema["type"] = var_props["type"]

            parameters["properties"][var_name] = var_schema

            if var_props["required"]:
                parameters["required"].append(var_name)

        return parameters


    def get_prompt(self, query: str) -> str:
        """Generate system prompt."""
        schema = json.dumps(self.get_parameter_json_schema(), ensure_ascii=False)

        self.prompt = self.CHAT_GENERATE_JSON_SYSTEM_MESSAGE_TEMPLATE.format(
            instruction=self.instruction,
            structure=schema,
            history=self.CHAT_EXAMPLE,
            text=query
        ).replace("{γγγ", "").replace("}γγγ", "")
        return self.prompt


class ParamExtractor(Generate, ABC):
    """Parameter extraction component."""

    component_name = "ParamExtractor"

    def get_dependent_components(self) -> list:
        """Get list of dependent upstream components."""
        components = set(
            para["component_id"].split("@")[0]
            for para in self._param.parameters
            if para.get("component_id")
            and "answer" not in para["component_id"].lower()
            and "begin" not in para["component_id"].lower()
        )
        return list(components)

    # def _validate_result(self, data: ParameterExtractorNodeData, result: dict) -> dict:
    #     """
    #     Validate result.
    #     """
    #     if len(data.parameters) != len(result):
    #         raise InvalidNumberOfParametersError("Invalid number of parameters")

    #     for parameter in data.parameters:
    #         if parameter.required and parameter.name not in result:
    #             raise RequiredParameterMissingError(f"Parameter {parameter.name} is required")

    #         if parameter.type == "select" and parameter.options and result.get(parameter.name) not in parameter.options:
    #             raise InvalidSelectValueError(f"Invalid `select` value for parameter {parameter.name}")

    #         if parameter.type == "number" and not isinstance(result.get(parameter.name), int | float):
    #             raise InvalidNumberValueError(f"Invalid `number` value for parameter {parameter.name}")

    #         if parameter.type == "bool" and not isinstance(result.get(parameter.name), bool):
    #             raise InvalidBoolValueError(f"Invalid `bool` value for parameter {parameter.name}")

    #         if parameter.type == "string" and not isinstance(result.get(parameter.name), str):
    #             raise InvalidStringValueError(f"Invalid `string` value for parameter {parameter.name}")

    #         if parameter.type.startswith("array"):
    #             parameters = result.get(parameter.name)
    #             if not isinstance(parameters, list):
    #                 raise InvalidArrayValueError(f"Invalid `array` value for parameter {parameter.name}")
    #             nested_type = parameter.type[6:-1]
    #             for item in parameters:
    #                 if nested_type == "number" and not isinstance(item, int | float):
    #                     raise InvalidArrayValueError(f"Invalid `array[number]` value for parameter {parameter.name}")
    #                 if nested_type == "string" and not isinstance(item, str):
    #                     raise InvalidArrayValueError(f"Invalid `array[string]` value for parameter {parameter.name}")
    #                 if nested_type == "object" and not isinstance(item, dict):
    #                     raise InvalidArrayValueError(f"Invalid `array[object]` value for parameter {parameter.name}")
    #     return result

    def _transform_result(self, result: dict) -> dict:
        """
        Transform result into standard format.
        """
        transformed_result = {}
        for key, value in self._param.variables.items():
            if key in result:
                # transform value
                if value["type"] == "number":
                    if isinstance(result[key], int | float):
                        transformed_result[key] = result[key]
                    elif isinstance(result[key], str):
                        try:
                            if "." in result[key]:
                                result[key] = float(result[key])
                            else:
                                result[key] = int(result[key])
                        except ValueError:
                            pass
                    else:
                        pass
                # TODO: bool is not supported in the current version
                # elif parameter.type == 'bool':
                #     if isinstance(result[parameter.name], bool):
                #         transformed_result[parameter.name] = bool(result[parameter.name])
                #     elif isinstance(result[parameter.name], str):
                #         if result[parameter.name].lower() in ['true', 'false']:
                #             transformed_result[parameter.name] = bool(result[parameter.name].lower() == 'true')
                #     elif isinstance(result[parameter.name], int):
                #         transformed_result[parameter.name] = bool(result[parameter.name])
                elif value["type"] in {"string", "select"}:
                    if isinstance(result[key], str):
                        transformed_result[key] = result[key]
                elif value["type"].startswith("array"):
                    if isinstance(result[key], list):
                        nested_type = value["type"][6:-1]
                        transformed_result[key] = []
                        for item in result[key]:
                            if nested_type == "number":
                                if isinstance(item, int | float):
                                    transformed_result[key].append(item)
                                elif isinstance(item, str):
                                    try:
                                        if "." in item:
                                            transformed_result[key].append(float(item))
                                        else:
                                            transformed_result[key].append(int(item))
                                    except ValueError:
                                        pass
                            elif nested_type == "string":
                                if isinstance(item, str):
                                    transformed_result[key].append(item)
                            elif nested_type == "object":
                                if isinstance(item, dict):
                                    transformed_result[key].append(item)

            if key not in transformed_result:
                if value["type"] == "number":
                    transformed_result[key] = 0
                elif value["type"] == "bool":
                    transformed_result[key] = False
                elif value["type"] in {"string", "select"}:
                    transformed_result[key] = ""
                elif value["type"].startswith("array"):
                    transformed_result[key] = []

        return transformed_result

    def _extract_complete_json_response(self, result: str) -> Optional[dict]:
        """
        Extract complete json response.
        """

        def extract_json(text):
            """
            From a given JSON started from '{' or '[' extract the complete JSON object.
            """
            stack = []
            for i, c in enumerate(text):
                if c in {"{", "["}:
                    stack.append(c)
                elif c in {"}", "]"}:
                    # check if stack is empty
                    if not stack:
                        return text[:i]
                    # check if the last element in stack is matching
                    if (c == "}" and stack[-1] == "{") or (c == "]" and stack[-1] == "["):
                        stack.pop()
                        if not stack:
                            return text[: i + 1]
                    else:
                        return text[:i]
            return None

        # extract json from the text
        for idx in range(len(result)):
            if result[idx] == "{" or result[idx] == "[":
                json_str = extract_json(result[idx:])
                if json_str:
                    try:
                        return json.loads(json_str)
                    except Exception:
                        pass
        return None

    def _run(self, history, **kwargs):
        """Run parameter extraction."""

        # Initialize chat model
        chat_model = LLMBundle(self._canvas.get_tenant_id(), LLMType.CHAT, self._param.llm_id)
        
        # Initialize input query
        self._param.inputs = []
        
        # Get input query and update kwargs
        for para in self._param.parameters:
            if not para.get("component_id"): continue
            component_id = para["component_id"].split("@")[0]
            if para["component_id"].lower().find("@") >= 0:
                cpn_id, key = para["component_id"].split("@")
                for p in self._canvas.get_component(cpn_id)["obj"]._param.query:
                    if p["key"] == key:
                        kwargs[para["key"]] = p.get("value", "")
                        self._param.inputs.append(
                            {"component_id": para["component_id"], "content": kwargs[para["key"]]})
                        break
                else:
                    assert False, f"Can't find parameter '{key}' for {cpn_id}"
                continue

            cpn = self._canvas.get_component(component_id)["obj"]
            if cpn.component_name.lower() == "answer":
                hist = self._canvas.get_history(1)
                if hist:
                    hist = hist[0]["content"]
                else:
                    hist = ""
                kwargs[para["key"]] = hist
                continue

            _, out = cpn.output(allow_partial=False)
            if "content" not in out.columns:
                kwargs[para["key"]] = ""
            else:
                kwargs[para["key"]] = "  - " + "\n - ".join(
                    [o if isinstance(o, str) else str(o) for o in out["content"]])
            self._param.inputs.append({"component_id": para["component_id"], "content": kwargs[para["key"]]})

        query = self.get_input()
        query = str(query["content"][0]) if "content" in query else ""
        print("query: ", query)

        # Generate messages
        # user_message = self._param.get_user_message(query)
        
        # Generate system prompt
        system_prompt = self._param.get_prompt(query)

        # Get response from LLM
        response = chat_model.chat(system_prompt, [{"role": "user", "content": "Output: "}], self._param.gen_conf())
        text_response = self._extract_complete_json_response(response)
        transformed_result = self._transform_result(text_response)

        # logging.debug(f"Response: {response}")

        return ParamExtractor.be_structured_json_output(transformed_result)

    @staticmethod
    def be_structured_json_output(result: dict) -> pd.DataFrame:
        """Convert result to structured json output."""
        try:
            # 使用 ensure_ascii=False 来正确处理中文
            json_str = json.dumps(result, ensure_ascii=False, indent=1)
            return pd.DataFrame({"content": [json_str]})
        except Exception as e:
            logging.error(f"Error converting result to JSON: {e}")
            return pd.DataFrame({"content": [str(result)]})