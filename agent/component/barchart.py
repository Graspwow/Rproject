import io
import json
import base64
from typing import Any
from abc import ABC
import matplotlib
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties, fontManager
from agent.component.base import ComponentBase, ComponentParamBase


def set_chinese_font():
    """Set up font that can display Chinese characters."""
    to_find_fonts = [
        "PingFang SC",
        "SimHei", 
        "Microsoft YaHei",
        "STSong",
        "SimSun",
        "Arial Unicode MS",
        "Noto Sans CJK SC",
        "Noto Sans CJK JP",
    ]
    installed_fonts = frozenset(fontInfo.name for fontInfo in fontManager.ttflist)
    for font in to_find_fonts:
        if font in installed_fonts:
            return FontProperties(font)
    return FontProperties()


# Configure matplotlib
matplotlib.use("Agg")  # Use non-interactive backend
plt.style.use("seaborn-v0_8-darkgrid")  # Use business theme
plt.rcParams["axes.unicode_minus"] = False
font_properties = set_chinese_font()
plt.rcParams["font.family"] = font_properties.get_name()


class BarChartParam(ComponentParamBase):
    """Define the Chart component parameters."""
    
    def __init__(self):
        super().__init__()
        self.variables = {
            "data": {
                "type": "string", 
                "description": "The data values separated by semicolons",
                "required": True
            },
            "x_axis": {
                "type": "string",
                "description": "The x-axis labels separated by semicolons", 
                "required": True
            },
            "chart_type": {
                "type": "string",
                "description": "Type of chart (bar/line/pie)",
                "required": True
            },
            "title": {
                "type": "string",
                "description": "Chart title",
                "required": False
            },
            "theme": {
                "type": "string",
                "description": "Chart theme (default/dark/light)",
                "required": False
            },
            "colors": {
                "type": "string",
                "description": "Custom colors separated by semicolons",
                "required": False
            }
        }

    def check(self):
        self.check_empty(self.variables, "[BarChart] Content")
        return True
        



class BarChart(ComponentBase, ABC):
    """Component for generating various types of charts."""
    
    component_name = "Chart"

    def _set_style(self, theme):
        """Set chart style based on theme."""
        if theme == "dark":
            plt.style.use("dark_background")
        elif theme == "light":
            plt.style.use("seaborn-v0_8")
        else:
            plt.style.use("seaborn-v0_8-darkgrid")

    def _run(self, history, **kwargs):
        """Generate a chart visualization based on parameters."""
        query = self.get_input()
        if "content" not in query:
            return self.be_output("No input data provided")

        try:
            content = query["content"].iloc[0]
            data_dict = json.loads(content) if isinstance(content, str) else content

            # Extract and validate data
            data = data_dict.get("data", "")
            if not data:
                return self.be_output("Please input data")
            data = data.split(";")
            data = [float(i) for i in data]

            # Handle parameters
            x_axis = data_dict.get("x_axis", "").split(";") if data_dict.get("x_axis") else None
            title = data_dict.get("title", "")
            theme = data_dict.get("theme", "default")
            colors = data_dict.get("colors", "").split(";") if data_dict.get("colors") else None
            chart_type = data_dict.get("chart_type", "bar")

            # Set style
            self._set_style(theme)

            # Create figure
            fig, ax = plt.subplots(figsize=(10, 8))

            # Set title if provided
            if title:
                ax.set_title(title, fontproperties=font_properties, pad=20)

            # Generate chart based on type
            if chart_type == "bar":
                if x_axis:
                    x_axis = [f"{label[:10]}..." if len(label) > 10 else label for label in x_axis]
                    bars = ax.bar(range(len(data)), data)
                    ax.set_xticks(range(len(data)))
                    ax.set_xticklabels(x_axis, rotation=45, ha="right", fontproperties=font_properties)
                    
                    # Add value labels on top of bars
                    for bar in bars:
                        height = bar.get_height()
                        ax.text(bar.get_x() + bar.get_width()/2., height,
                               f'{height:,.0f}', ha='center', va='bottom')
                else:
                    ax.bar(range(len(data)), data)

            elif chart_type == "pie":
                if x_axis:
                    wedges, texts, autotexts = ax.pie(data, labels=x_axis, autopct='%1.1f%%',
                                                     colors=colors)
                    # Make percentage labels easier to read
                    plt.setp(autotexts, size=8, weight="bold")
                    plt.setp(texts, size=10)
                else:
                    ax.pie(data, autopct='%1.1f%%')

            elif chart_type == "line":
                if x_axis:
                    x_axis = [f"{label[:10]}..." if len(label) > 10 else label for label in x_axis]
                    line = ax.plot(range(len(data)), data, marker='o')
                    ax.set_xticks(range(len(data)))
                    ax.set_xticklabels(x_axis, rotation=45, ha="right", fontproperties=font_properties)
                    
                    # Add value labels on points
                    for i, value in enumerate(data):
                        ax.text(i, value, f'{value:,.0f}', ha='center', va='bottom')
                else:
                    ax.plot(data, marker='o')

            # Add grid for bar and line charts
            if chart_type in ["bar", "line"]:
                ax.grid(True, linestyle='--', alpha=0.7)

            # Adjust layout to prevent label cutoff
            plt.tight_layout()

            # Convert plot to base64 image
            buffer = io.BytesIO()
            fig.savefig(buffer, format="png", bbox_inches='tight', dpi=300)
            buffer.seek(0)
            plt.close(fig)
            
            image_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')
            
            # Prepare response data
            chart_data = {
                "data": data,
                "chart_type": chart_type,
                "theme": theme
            }
            if x_axis:
                chart_data["x_axis"] = x_axis
            if title:
                chart_data["title"] = title

            return self.be_structured_json_output({
                "type": "image/png",
                "data": image_base64,
                "chart_data": chart_data
            })

        except Exception as e:
            return self.be_output(f"Error generating chart: {str(e)}")