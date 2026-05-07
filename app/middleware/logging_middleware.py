"""
请求日志中间件

记录每个 HTTP 请求的详细信息，包括：
- 请求方法、路径、客户端 IP
- 请求体摘要（避免超大日志）
- 响应状态码、响应体摘要
- 请求处理耗时

此中间件基于 ASGI 规范实现，支持异步处理，不会阻塞请求。
"""

import json
import time
import uuid
from typing import Callable, Optional

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class LoggingMiddleware(BaseHTTPMiddleware):
    """
    请求/响应日志中间件

    基于 Starlette BaseHTTPMiddleware 实现，
    在每个请求处理前后插入日志记录逻辑。
    """

    # 请求体最大打印长度（超过则截断）
    MAX_BODY_LOG_LENGTH: int = 500

    # 响应体最大打印长度（超过则截断）
    MAX_RESPONSE_LOG_LENGTH: int = 500

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """
        中间件核心调度方法

        在请求处理前后分别记录日志，并计算处理耗时。

        Args:
            request: FastAPI 请求对象
            call_next: 调用下一个中间件或路由处理器的函数

        Returns:
            Response 响应对象
        """
        import logging

        logger = logging.getLogger("app.request")

        # 生成唯一请求 ID，用于链路追踪
        request_id = str(uuid.uuid4())[:8]
        request.state.request_id = request_id

        # 记录请求开始时间
        start_time = time.time()

        # 提取请求信息
        method = request.method
        path = request.url.path
        query = str(request.query_params) if request.query_params else ""
        client_ip = request.client.host if request.client else "unknown"

        # 尝试读取请求体摘要（仅非文件上传请求）
        body_summary = ""
        content_type = request.headers.get("content-type", "")
        if "multipart/form-data" not in content_type and "application/octet-stream" not in content_type:
            try:
                body_bytes = await request.body()
                if body_bytes:
                    body_text = body_bytes.decode("utf-8", errors="replace")
                    if len(body_text) > self.MAX_BODY_LOG_LENGTH:
                        body_summary = body_text[:self.MAX_BODY_LOG_LENGTH] + "... [截断]"
                    else:
                        body_summary = body_text
                # 重新设置请求体，以便后续路由处理能读取
                # FastAPI 的 Request 对象读取 body 后需要重新包装
                async def receive() -> Message:
                    return {"type": "http.request", "body": body_bytes}
                request = Request(request.scope, receive, request._send)
            except Exception:
                body_summary = "[无法读取请求体]"

        # 记录请求开始日志
        logger.info(
            f"[{request_id}] --> {method} {path}{'?' + query if query else ''} "
            f"| Client: {client_ip}"
        )
        if body_summary:
            logger.debug(f"[{request_id}] Request Body: {body_summary}")

        # 调用后续处理器（路由或下一个中间件）
        try:
            response = await call_next(request)
        except Exception as exc:
            # 如果后续处理器抛出异常，记录错误日志并重新抛出
            elapsed = (time.time() - start_time) * 1000
            logger.error(
                f"[{request_id}] <-- {method} {path} | "
                f"Status: ERROR | Time: {elapsed:.2f}ms | Error: {exc}"
            )
            raise

        # 计算处理耗时
        elapsed = (time.time() - start_time) * 1000

        # 提取响应信息
        status_code = response.status_code

        # 记录响应日志
        logger.info(
            f"[{request_id}] <-- {method} {path} | "
            f"Status: {status_code} | Time: {elapsed:.2f}ms"
        )

        return response


def setup_logging(level: str = "INFO") -> None:
    """
    配置应用日志格式和级别

    设置统一的日志格式，包含时间、日志级别、模块名和消息。

    Args:
        level: 日志级别字符串，例如 "INFO", "DEBUG"
    """
    import logging
    import sys

    # 将字符串级别转换为 logging 常量
    log_level = getattr(logging, level.upper(), logging.INFO)

    # 定义统一日志格式
    log_format = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    date_format = "%Y-%m-%d %H:%M:%S"

    # 配置根日志处理器
    logging.basicConfig(
        level=log_level,
        format=log_format,
        datefmt=date_format,
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )

    # 降低第三方库的日志级别，避免噪声
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
