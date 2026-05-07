"""
FastAPI 主启动文件

应用入口，负责：
1. 创建 FastAPI 应用实例
2. 注册全局中间件（CORS、请求日志）
3. 注册全局异常处理器
4. 挂载业务路由
5. 配置启动参数

启动命令（开发环境）：
    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

启动命令（生产环境）：
    uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
"""

import logging

from fastapi import FastAPI

from app.config import get_settings
from app.exceptions import register_exception_handlers
from app.middleware.cors import setup_cors
from app.middleware.logging_middleware import LoggingMiddleware, setup_logging
from app.routers.courseware import router as courseware_router

# 配置日志（在应用创建之前执行，确保所有模块使用统一日志配置）
settings = get_settings()
setup_logging(level=settings.log_level)

logger = logging.getLogger(__name__)

# ==========================================
# 创建 FastAPI 应用实例
# ==========================================

app = FastAPI(
    # API 文档标题
    title="AI 课件生成服务",
    # API 文档描述
    description="""
基于 FastAPI + LangChain + LangGraph 构建的 AI 课件生成后端服务。

核心能力：
- 接收前端用户课件生成需求
- 通过 LangGraph 编排多节点工作流：意图解析 -> 生成大纲 -> 生成内容 -> 转 JSON -> 校验 -> 自动重试
- 输出符合前端课件编辑器标准的 JSON 结构，可直接被画布渲染
- 支持多模型兼容配置（OpenAI、DeepSeek、通义千问等）
    """,
    # API 版本号
    version="1.0.0",
    # 是否启用 Swagger UI 文档（/docs）
    docs_url="/docs" if settings.is_development else None,
    # 是否启用 ReDoc 文档（/redoc）
    redoc_url="/redoc" if settings.is_development else None,
    # OpenAPI JSON 路径
    openapi_url="/openapi.json" if settings.is_development else None,
)

# ==========================================
# 注册中间件
# ==========================================

# 1. CORS 跨域中间件（必须尽早注册，确保预检请求能正确响应）
setup_cors(app)
logger.info("[启动] CORS 中间件注册完成")

# 2. 请求日志中间件
app.add_middleware(LoggingMiddleware)
logger.info("[启动] 请求日志中间件注册完成")

# ==========================================
# 注册全局异常处理器
# ==========================================

register_exception_handlers(app)
logger.info("[启动] 全局异常处理器注册完成")

# ==========================================
# 挂载业务路由
# ==========================================

# 课件生成路由，前缀为 /api/v1/courseware
app.include_router(
    courseware_router,
    prefix="/api/v1/courseware",
    tags=["课件生成"],
)
logger.info("[启动] 课件生成路由挂载完成: /api/v1/courseware")


# ==========================================
# 根路径重定向
# ==========================================

@app.get("/", tags=["根路径"], summary="根路径")
async def root() -> dict:
    """
    根路径响应

    返回服务基本信息和可用接口指引。
    """
    return {
        "name": "AI 课件生成服务",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/api/v1/courseware/health",
        "generate": "POST /api/v1/courseware/generate",
        "generate_stream": "POST /api/v1/courseware/generate/stream",
    }


# ==========================================
# 启动事件
# ==========================================

@app.on_event("startup")
async def startup_event() -> None:
    """
    应用启动事件

    服务启动时执行一次性初始化操作，例如：
    - 打印启动日志
    - 校验关键配置
    - 预热连接池（如有需要）
    """
    logger.info("=" * 50)
    logger.info("AI 课件生成服务启动")
    logger.info(f"环境: {settings.env}")
    logger.info(f"模型: {settings.openai_model}")
    logger.info(f"API Base: {settings.openai_api_base}")
    logger.info(f"日志级别: {settings.log_level}")
    logger.info(f"最大重试次数: {settings.max_retries}")
    logger.info("=" * 50)

    # 校验大模型配置，仅打印警告，不阻止启动（允许用户启动后再配置 .env）
    config_error = settings.validate_llm_config()
    if config_error:
        logger.warning(f"[启动警告] 大模型配置不完整: {config_error}")
        logger.warning("[启动警告] 请在 .env 文件中配置 OPENAI_API_KEY 后重启服务")
    else:
        logger.info("[启动] 大模型配置校验通过")


@app.on_event("shutdown")
async def shutdown_event() -> None:
    """
    应用关闭事件

    服务关闭时执行清理操作，例如：
    - 关闭数据库连接
    - 释放资源
    """
    logger.info("AI 课件生成服务关闭")


# ==========================================
# 直接运行入口（开发调试用）
# ==========================================

if __name__ == "__main__":
    import uvicorn

    # 开发环境直接运行此文件即可启动服务
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.is_development,
        log_level=settings.log_level.lower(),
    )
