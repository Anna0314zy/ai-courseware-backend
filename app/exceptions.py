"""
全局异常处理模块

定义业务自定义异常类，并注册 FastAPI 全局异常处理器，
确保所有错误都以统一的 JSON 格式返回给前端。
"""

import traceback
from typing import Any, Dict, Optional

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError as PydanticValidationError


# ==========================================
# 自定义业务异常类
# ==========================================

class CoursewareGenError(Exception):
    """
    课件生成业务异常基类

    所有与课件生成相关的业务错误都应继承此类，
    便于统一捕获和处理。
    """

    def __init__(self, message: str, code: str = "COURSEWARE_ERROR", status_code: int = 500):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class IntentParseError(CoursewareGenError):
    """意图解析失败异常"""

    def __init__(self, message: str = "意图解析失败"):
        super().__init__(message, code="INTENT_PARSE_ERROR", status_code=400)


class OutlineGenerateError(CoursewareGenError):
    """大纲生成失败异常"""

    def __init__(self, message: str = "课件大纲生成失败"):
        super().__init__(message, code="OUTLINE_GENERATE_ERROR", status_code=500)


class PageContentGenerateError(CoursewareGenError):
    """页面内容生成失败异常"""

    def __init__(self, message: str = "页面内容生成失败"):
        super().__init__(message, code="PAGE_CONTENT_GENERATE_ERROR", status_code=500)


class JsonConvertError(CoursewareGenError):
    """JSON 转换失败异常"""

    def __init__(self, message: str = "课件 JSON 结构转换失败"):
        super().__init__(message, code="JSON_CONVERT_ERROR", status_code=500)


class JsonValidationError(CoursewareGenError):
    """JSON 校验失败异常（超过重试次数后抛出）"""

    def __init__(self, message: str = "课件 JSON 结构校验失败，已达到最大重试次数"):
        super().__init__(message, code="JSON_VALIDATION_ERROR", status_code=500)


class LLMError(CoursewareGenError):
    """大模型调用异常"""

    def __init__(self, message: str = "大模型服务调用失败"):
        super().__init__(message, code="LLM_ERROR", status_code=503)


class ConfigError(CoursewareGenError):
    """配置错误异常"""

    def __init__(self, message: str = "服务配置错误"):
        super().__init__(message, code="CONFIG_ERROR", status_code=500)


# ==========================================
# 统一错误响应格式
# ==========================================

def build_error_response(
    code: str,
    message: str,
    status_code: int = 500,
    detail: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    构建统一的错误响应体

    Args:
        code: 业务错误码
        message: 错误描述信息
        status_code: HTTP 状态码
        detail: 详细错误信息（仅在开发环境返回）

    Returns:
        标准化的错误响应字典
    """
    response: Dict[str, Any] = {
        "code": code,
        "message": message,
        "data": None,
    }
    if detail is not None:
        response["detail"] = detail
    return response


# ==========================================
# 全局异常处理器注册
# ==========================================

def register_exception_handlers(app: FastAPI) -> None:
    """
    向 FastAPI 应用注册全局异常处理器

    覆盖常见的异常类型，确保任何未处理的错误都不会暴露内部堆栈，
    而是以统一的 JSON 格式返回给调用方。

    Args:
        app: FastAPI 应用实例
    """

    # ---- 1. 自定义业务异常 ----
    @app.exception_handler(CoursewareGenError)
    async def handle_courseware_error(request: Request, exc: CoursewareGenError) -> JSONResponse:
        """捕获所有课件生成业务异常"""
        from app.config import get_settings

        settings = get_settings()
        detail = None
        # 开发环境下返回详细堆栈，便于调试
        if settings.is_development:
            detail = traceback.format_exc()

        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_response(
                code=exc.code,
                message=exc.message,
                detail=detail,
            ),
        )

    # ---- 2. FastAPI 请求参数校验失败 ----
    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        """捕获请求参数校验错误（如必填字段缺失、类型不匹配）"""
        errors = exc.errors()
        # 提取第一条错误的简化信息
        first_error = errors[0] if errors else {}
        loc = " -> ".join(str(x) for x in first_error.get("loc", []))
        msg = first_error.get("msg", "请求参数校验失败")

        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=build_error_response(
                code="PARAM_VALIDATION_ERROR",
                message=f"参数校验失败: [{loc}] {msg}",
                detail=errors if len(errors) > 1 else None,
            ),
        )

    # ---- 3. Pydantic 数据模型校验失败 ----
    @app.exception_handler(PydanticValidationError)
    async def handle_pydantic_error(request: Request, exc: PydanticValidationError) -> JSONResponse:
        """捕获 Pydantic 模型校验错误（通常由 LLM 输出不符合 Schema 引起）"""
        errors = exc.errors()
        first_error = errors[0] if errors else {}
        loc = " -> ".join(str(x) for x in first_error.get("loc", []))
        msg = first_error.get("msg", "数据模型校验失败")

        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=build_error_response(
                code="DATA_VALIDATION_ERROR",
                message=f"数据结构校验失败: [{loc}] {msg}",
                detail=errors if len(errors) > 1 else None,
            ),
        )

    # ---- 4. 通用异常兜底 ----
    @app.exception_handler(Exception)
    async def handle_generic_error(request: Request, exc: Exception) -> JSONResponse:
        """捕获所有未被上述处理器处理的异常（兜底保护）"""
        from app.config import get_settings

        settings = get_settings()
        detail = None
        if settings.is_development:
            detail = traceback.format_exc()

        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=build_error_response(
                code="INTERNAL_ERROR",
                message="服务器内部错误，请稍后重试",
                detail=detail,
            ),
        )
