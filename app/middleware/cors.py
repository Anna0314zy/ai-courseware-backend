"""
CORS 跨域配置模块

为 FastAPI 应用配置跨域资源共享（CORS），
允许前端应用从不同域名/端口访问本服务。

生产环境应严格限制允许的域名，开发环境可放宽。
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings


def setup_cors(app: FastAPI) -> None:
    """
    向 FastAPI 应用注册 CORS 中间件

    根据配置文件中的 CORS 相关设置，动态配置允许的源、方法和头部。

    Args:
        app: FastAPI 应用实例
    """
    settings = get_settings()

    # 获取允许的源列表
    origins = settings.cors_origin_list

    # 注册 CORS 中间件
    app.add_middleware(
        CORSMiddleware,
        # 允许访问的源列表
        allow_origins=origins,
        # 是否允许携带凭证（cookies、authorization headers）
        allow_credentials=settings.cors_allow_credentials,
        # 允许的所有 HTTP 方法
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
        # 允许的所有请求头部
        allow_headers=[
            "*",
            "Content-Type",
            "Authorization",
            "X-Request-ID",
            "Accept",
            "Origin",
        ],
        # 预检请求（OPTIONS）缓存时间，单位秒
        max_age=600,
    )
