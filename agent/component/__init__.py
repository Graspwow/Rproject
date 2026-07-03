import importlib
from .begin import Begin, BeginParam
from .generate import Generate, GenerateParam
from .retrieval import Retrieval, RetrievalParam
from .answer import Answer, AnswerParam
from .categorize import Categorize, CategorizeParam
from .switch import Switch, SwitchParam
from .relevant import Relevant, RelevantParam
from .message import Message, MessageParam
from .rewrite import RewriteQuestion, RewriteQuestionParam
from .keywords import KeywordExtract, KeywordExtractParam
from .concentrator import Concentrator, ConcentratorParam
from .baidu import Baidu, BaiduParam
from .duckduckgo import DuckDuckGo, DuckDuckGoParam
from .wikipedia import Wikipedia, WikipediaParam
from .pubmed import PubMed, PubMedParam
from .arxiv import ArXiv, ArXivParam
from .google import Google, GoogleParam
from .bing import Bing, BingParam
from .googlescholar import GoogleScholar, GoogleScholarParam
from .deepl import DeepL, DeepLParam
from .github import GitHub, GitHubParam
from .baidufanyi import BaiduFanyi, BaiduFanyiParam
from .qweather import QWeather, QWeatherParam
from .exesql import ExeSQL, ExeSQLParam
from .yahoofinance import YahooFinance, YahooFinanceParam
from .wencai import WenCai, WenCaiParam
from .jin10 import Jin10, Jin10Param
from .tushare import TuShare, TuShareParam
from .akshare import AkShare, AkShareParam
from .crawler import Crawler, CrawlerParam
from .invoke import Invoke, InvokeParam
from .paramextractor import ParamExtractor, ParamExtractorParam
from .barchart import BarChart, BarChartParam
from .template import Template, TemplateParam
from .image_gen import ImgGenerate, ImgGenerateParam
from .iteration import Iteration, IterationParam
from .iterationitem import IterationItem, IterationItemParam


def component_class(class_name):
    """
    根据类名导入模块并获取对应的类。

    参数:
    class_name (str): 组件类的名称。

    返回:
    class: 返回从模块中获取的类。
    """
    # 导入模块，名称为"agent.component"
    m = importlib.import_module("agent.component")
    # 从导入的模块中获取指定名称的类
    c = getattr(m, class_name)
    # 返回获取到的类
    return c

