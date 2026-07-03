import re
from agent.component.base import ComponentBase, ComponentParamBase


class ConvertorParam(ComponentParamBase):
    """
    Define the Convertor component parameters.
    """

    def __init__(self):
        super().__init__()
        self.format = ""
        self.parameters = []

    def check(self):
        self.check_empty(self.format, "[Convertor] Format")
        return True


class ConvertorComponent(ComponentBase):
    component_name = "ConvertorComponent"

    def get_dependent_components(self):
        return list(
            set([para["component_id"].split("@")[0] for para in self._param.parameters if para.get("component_id")]))

    def _run(self, **kwargs):
        format_string = self._param.format
        self._param.inputs = []

        for para in self._param.parameters:
            if not para.get("component_id"):
                continue

            component_id = para["component_id"].split("@")[0]
            cpn = self._canvas.get_component(component_id)["obj"]

            if component_id.lower().find("@") >= 0:
                cpn_id, key = component_id.split("@")
                for p in self._canvas.get_component(cpn_id)["obj"]._param.query:
                    if p["key"] == key:
                        kwargs[para["key"]] = p.get("value", "")
                        self._param.inputs.append(
                            {"component_id": para["component_id"], "content": kwargs[para["key"]]})
                        break
                else:
                    assert False, f"Can't find parameter '{key}' for {cpn_id}"
                continue

            _, output = cpn.output(allow_partial=False)

            if "content" not in output.columns:
                kwargs[para["key"]] = ""
            else:
                kwargs[para["key"]] = self._convert_format(output["content"], format_string)

            self._param.inputs.append({"component_id": para["component_id"], "content": kwargs[para["key"]]})

        return self.be_output(kwargs)

    def _convert_format(self, content_list, format_string):
        # 这里你可以添加任意格式转化的逻辑。例如：
        return format_string.format(*content_list)
