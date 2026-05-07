"""
大模型客户端封装模块

封装 LangChain 的 LLM 调用逻辑，提供统一的同步/异步结构化输出接口。
通过配置化设计支持多种 OpenAI 格式兼容的模型服务商（OpenAI、DeepSeek、通义千问等）。

核心能力：
1. 工厂模式初始化 LLM 实例
2. with_structured_output 强制模型按 Pydantic Schema 返回
3. 自动回退：当模型不支持 function_calling 时，回退到 JSON 文本解析模式
4. 统一的异常转换（将底层异常转为业务异常）
5. 支持同步和异步调用

兼容性说明：
- OpenAI GPT 系列、DeepSeek-V3(deepseek-chat)、通义千问：支持 function_calling
- DeepSeek-R1(deepseek-reasoner)、部分国产模型：不支持 function_calling，自动回退到 JSON 模式
"""

import json
import logging
import re
from typing import Type, TypeVar

from langchain_openai import ChatOpenAI
from pydantic import BaseModel, ValidationError as PydanticValidationError

from app.config import get_settings
from app.exceptions import ConfigError, LLMError

logger = logging.getLogger(__name__)

# 泛型类型变量，用于结构化输出方法
T = TypeVar("T", bound=BaseModel)


def get_llm(temperature: float | None = None) -> ChatOpenAI:
    """
    获取配置好的大模型实例（工厂函数）

    根据全局配置初始化 ChatOpenAI，支持多模型服务商兼容：
    - OpenAI 官方 API（默认）
    - DeepSeek（配置 OPENAI_API_BASE=https://api.deepseek.com/v1）
    - 通义千问（配置 OPENAI_API_BASE=https://dashscope.aliyuncs.com/compatible-mode/v1）
    - 其他兼容 OpenAI 格式的服务商

    Args:
        temperature: 临时覆盖的温度参数，不传则使用全局配置

    Returns:
        配置好的 ChatOpenAI 实例

    Raises:
        ConfigError: 当大模型配置不完整时抛出
    """
    settings = get_settings()

    # 校验大模型配置
    config_error = settings.validate_llm_config()
    if config_error:
        logger.error(f"LLM 配置错误: {config_error}")
        raise ConfigError(config_error)

    # 使用传入的温度参数或全局配置
    model_temperature = temperature if temperature is not None else settings.model_temperature

    # 初始化 ChatOpenAI
    # base_url 参数支持切换不同服务商的 API 地址
    llm = ChatOpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.openai_api_base,
        model=settings.openai_model,
        temperature=model_temperature,
        # 禁用默认重试，由业务层控制重试逻辑
        max_retries=0,
        # 请求超时时间（秒）
        timeout=120
    )

    logger.debug(
        f"LLM 实例初始化完成: model={settings.openai_model}, "
        f"base_url={settings.openai_api_base}, temperature={model_temperature}"
    )

    return llm


def _is_function_calling_unsupported(exc: Exception) -> bool:
    """
    判断异常是否由模型不支持 function_calling / tool_choice 引起

    部分模型（如 DeepSeek-R1/deepseek-reasoner）不支持 function calling 模式，
    会返回包含 "tool_choice"、"function_call"、"does not support" 等关键字的错误。

    Args:
        exc: 捕获到的异常

    Returns:
        如果是 function calling 不支持的报错，返回 True
    """
    error_str = str(exc).lower()
    keywords = ["tool_choice", "function_call", "does not support", "not support function"]
    return any(kw in error_str for kw in keywords)


def _clean_json_content(content: str) -> str:
    """
    清理模型返回内容中的 Markdown 代码块标记和非法控制字符

    模型可能返回 ```json {...} ``` 或 ``` {...} ``` 格式的内容，
    需要提取其中的纯 JSON 字符串。
    同时清除 JSON 字符串中不允许出现的控制字符（\x00-\x1f 中除标准转义外的字符），
    避免 json.loads() 报 "Invalid control character" 错误。

    Args:
        content: 模型原始返回文本

    Returns:
        清理后的 JSON 字符串
    """
    content = content.strip()
    # 移除开头的 ```json 或 ```
    if content.startswith("```json"):
        content = content[7:]
    elif content.startswith("```"):
        content = content[3:]
    # 移除结尾的 ```
    if content.endswith("```"):
        content = content[:-3]
    content = content.strip()

    # 清除 JSON 字符串中不允许的控制字符
    # 保留 \t (\x09)、\n (\x0a)、\r (\x0d)，移除其他 \x00-\x1f 字符
    content = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', content)

    return content


def _invoke_json_mode(
    prompt: str,
    output_schema: Type[T],
    temperature: float | None = None,
) -> T:
    """
    同步 JSON 模式调用（function_calling 不支持时的回退方案）

    直接调用 LLM，在提示词中要求输出 JSON，然后手动解析并校验。

    Args:
        prompt: 发送给大模型的提示词
        output_schema: 期望输出的 Pydantic 模型类
        temperature: 临时覆盖的温度参数

    Returns:
        解析后的 Pydantic 模型实例
    """
    try:
        llm = get_llm(temperature=temperature)

        # 生成期望的 JSON Schema 并附加到提示词中，帮助 LLM 精确输出
        schema_json = json.dumps(output_schema.model_json_schema(), ensure_ascii=False, indent=2)
        json_prompt = (
            f"{prompt}\n\n"
            "【重要】请直接输出合法的 JSON 对象，不要添加 Markdown 代码块标记（如 ```json），"
            "不要添加任何额外的解释文字或注释。确保 JSON 格式正确且可被直接解析。\n\n"
            f"【期望的 JSON Schema】\n{schema_json}"
        )

        logger.debug(f"同步 JSON 模式调用，期望输出: {output_schema.__name__}")

        # 普通 LLM 调用
        response = llm.invoke(json_prompt)
        content = response.content if hasattr(response, "content") else str(response)
        content = _clean_json_content(content)

        logger.info(f"[LLM] 原始输出内容: {content[:800]}")

        # 解析 JSON 并转换为 Pydantic 模型
        data = json.loads(content)
        result = output_schema.model_validate(data)

        logger.debug(f"LLM 同步 JSON 模式调用成功")
        return result

    except json.JSONDecodeError as exc:
        error_msg = f"大模型返回内容 JSON 解析失败: {str(exc)}"
        logger.error(error_msg)
        raise LLMError(error_msg)
    except PydanticValidationError as exc:
        error_msg = f"大模型返回内容不符合 Schema: {str(exc)}"
        logger.error(error_msg)
        raise LLMError(error_msg)
    except Exception as exc:
        error_msg = f"大模型同步 JSON 模式调用失败: {str(exc)}"
        logger.error(error_msg, exc_info=True)
        raise LLMError(error_msg)


async def _ainvoke_json_mode(
    prompt: str,
    output_schema: Type[T],
    temperature: float | None = None,
) -> T:
    """
    异步 JSON 模式调用（function_calling 不支持时的回退方案）

    直接调用 LLM，在提示词中要求输出 JSON，然后手动解析并校验。

    Args:
        prompt: 发送给大模型的提示词
        output_schema: 期望输出的 Pydantic 模型类
        temperature: 临时覆盖的温度参数

    Returns:
        解析后的 Pydantic 模型实例
    """
    try:
        llm = get_llm(temperature=temperature)

        # 生成期望的 JSON Schema 并附加到提示词中，帮助 LLM 精确输出
        schema_json = json.dumps(output_schema.model_json_schema(), ensure_ascii=False, indent=2)
        json_prompt = (
            f"{prompt}\n\n"
            "【重要】请直接输出合法的 JSON 对象，不要添加 Markdown 代码块标记（如 ```json），"
            "不要添加任何额外的解释文字或注释。确保 JSON 格式正确且可被直接解析。\n\n"
            f"【期望的 JSON Schema】\n{schema_json}"
        )

        logger.debug(f"异步 JSON 模式调用，期望输出: {output_schema.__name__}")

        # 普通异步 LLM 调用
        response = await llm.ainvoke(json_prompt)
        content = response.content if hasattr(response, "content") else str(response)
        content = _clean_json_content(content)

        logger.info(f"[LLM] 原始输出内容: {content[:800]}")

        # 解析 JSON 并转换为 Pydantic 模型
        data = json.loads(content)
        result = output_schema.model_validate(data)

        logger.debug(f"LLM 异步 JSON 模式调用成功")
        return result

    except json.JSONDecodeError as exc:
        error_msg = f"大模型返回内容 JSON 解析失败: {str(exc)}"
        logger.error(error_msg)
        raise LLMError(error_msg)
    except PydanticValidationError as exc:
        error_msg = f"大模型返回内容不符合 Schema: {str(exc)}"
        logger.error(error_msg)
        raise LLMError(error_msg)
    except Exception as exc:
        error_msg = f"大模型异步 JSON 模式调用失败: {str(exc)}"
        logger.error(error_msg, exc_info=True)
        raise LLMError(error_msg)


def invoke_structured(
    prompt: str,
    output_schema: Type[T],
    temperature: float | None = None,
) -> T:
    """
    同步调用大模型，强制按指定 Schema 返回结构化数据

    优先使用 function_calling 模式，如果模型不支持（如 DeepSeek-R1），
    自动回退到 JSON 文本解析模式。

    Args:
        prompt: 发送给大模型的提示词
        output_schema: 期望输出的 Pydantic 模型类
        temperature: 临时覆盖的温度参数

    Returns:
        解析后的 Pydantic 模型实例

    Raises:
        LLMError: 当大模型调用失败或输出不符合 Schema 时抛出
    """
    try:
        llm = get_llm(temperature=temperature)

        # 绑定结构化输出：强制模型按 output_schema 的字段格式返回 JSON
        structured_llm = llm.with_structured_output(
            output_schema,
            method="function_calling",  # 优先使用 function calling 模式
        )

        logger.debug(f"同步调用 LLM，期望输出: {output_schema.__name__}")

        # 调用大模型
        result = structured_llm.invoke(prompt)

        logger.debug(f"LLM 同步调用成功，输出类型: {type(result).__name__}")
        return result

    except Exception as exc:
        # 判断是否为模型不支持 function_calling 的报错
        if _is_function_calling_unsupported(exc):
            logger.warning(
                f"当前模型不支持 function_calling，自动回退到 JSON 模式。"
                f"原始错误: {str(exc)[:120]}"
            )
            return _invoke_json_mode(prompt, output_schema, temperature)

        # 其他错误直接抛出
        error_msg = f"大模型同步调用失败: {str(exc)}"
        logger.error(error_msg, exc_info=True)
        raise LLMError(error_msg)


async def ainvoke_structured(
    prompt: str,
    output_schema: Type[T],
    temperature: float | None = None,
) -> T:
    """
    异步调用大模型，强制按指定 Schema 返回结构化数据

    优先使用 function_calling 模式，如果模型不支持（如 DeepSeek-R1），
    自动回退到 JSON 文本解析模式。

    这是业务代码中主要使用的调用方式，与 FastAPI 的异步架构兼容。

    Args:
        prompt: 发送给大模型的提示词
        output_schema: 期望输出的 Pydantic 模型类
        temperature:
            - 高创意任务（如内容生成）可用 0.7 ~ 1.0
            - 低创意任务（如格式转换、校验）建议用 0.0 ~ 0.3

    Returns:
        解析后的 Pydantic 模型实例

    Raises:
        LLMError: 当大模型调用失败或输出不符合 Schema 时抛出
    """
    try:
        llm = get_llm(temperature=temperature)

        # 绑定结构化输出
        structured_llm = llm.with_structured_output(
            output_schema,
            method="function_calling",
        )

        logger.debug(f"异步调用 LLM，期望输出: {output_schema.__name__}")

        # 异步调用大模型
        result = await structured_llm.ainvoke(prompt)

        logger.debug(f"LLM 异步调用成功，输出类型: {type(result).__name__}")
        return result

    except Exception as exc:
        # 判断是否为模型不支持 function_calling 的报错
        if _is_function_calling_unsupported(exc):
            logger.warning(
                f"当前模型不支持 function_calling，自动回退到 JSON 模式。"
                f"原始错误: {str(exc)[:120]}"
            )
            return await _ainvoke_json_mode(prompt, output_schema, temperature)

        # 其他错误直接抛出
        error_msg = f"大模型异步调用失败: {str(exc)}"
        logger.error(error_msg, exc_info=True)
        raise LLMError(error_msg)


def build_system_prompt(role_description: str) -> str:
    """
    构建系统提示词前缀

    为不同的工作流节点提供统一的系统角色设定，
    提升大模型输出的稳定性和一致性。

    Args:
        role_description: 角色描述，例如 "课件大纲生成专家"

    Returns:
        格式化后的系统提示词
    """
    return (
        f"你是一位专业的{role_description}。"
        "你的任务是根据用户输入，严格按照指定的 JSON 格式返回结果。"
        "请确保输出格式正确，字段完整，不要添加任何额外的解释文字。"
    )
