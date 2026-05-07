"""
课件生成接口路由

提供课件生成相关的 HTTP API 接口，包括：
1. POST /generate：接收用户课件生成需求，异步调用 LangGraph 工作流，返回生成的课件 JSON
2. GET /health：服务健康检查

所有接口返回统一的 ApiResponse 包装格式，前端可按统一方式解析。
"""

import logging
from typing import Any, Dict

from fastapi import APIRouter, status

from app.config import get_settings
from app.exceptions import JsonValidationError
from app.models.courseware import Courseware
from app.models.schemas import ApiResponse, GenerateRequest, GenerateResponse
from app.workflows.courseware_graph import courseware_graph

logger = logging.getLogger(__name__)

# 创建路由实例，前缀由主应用在挂载时指定
router = APIRouter()


@router.post(
    "/generate",
    response_model=ApiResponse[GenerateResponse],
    status_code=status.HTTP_200_OK,
    summary="生成课件",
    description="接收用户课件生成需求，通过 LangGraph 多节点工作流编排，返回可直接被前端画布渲染的课件 JSON 数据。",
)
async def generate_courseware(request: GenerateRequest) -> Dict[str, Any]:
    """
    课件生成接口

    工作流执行流程：
    1. 意图解析：将用户输入标准化为结构化意图
    2. 大纲生成：根据意图生成课件页面结构
    3. 内容生成：为每页生成详细文本和布局建议
    4. JSON 转换：将内容转为前端编辑器标准格式
    5. 格式校验：验证 JSON 结构完整性
    6. 自动重试：校验失败时自动修正，最多重试 MAX_RETRIES 次

    Args:
        request: 课件生成请求参数

    Returns:
        统一包装的 ApiResponse，data 字段包含生成的课件和摘要信息

    Raises:
        JsonValidationError: 当生成的课件 JSON 经过多次重试仍无法通过校验时抛出
        LLMError: 当大模型服务调用失败时抛出
    """
    logger.info(f"[接口] 收到课件生成请求: topic={request.topic}")

    # 构建 LangGraph 工作流的初始状态
    initial_state: Dict[str, Any] = {
        # 原始用户输入
        "topic": request.topic,
        "grade": request.grade,
        "subject": request.subject,
        "page_count": request.page_count,
        "style": request.style,
        "requirements": request.requirements,
        # 控制字段初始化
        "retry_count": 0,
        "error_message": None,
        # 中间产物初始为空
        "intent": None,
        "outline": None,
        "page_contents": None,
        "courseware": None,
        "validation_result": None,
    }

    # 异步执行 LangGraph 工作流
    # ainvoke 会依次执行所有节点，直到到达 END
    result_state = await courseware_graph.ainvoke(initial_state)

    # 提取工作流结果
    courseware = result_state.get("courseware")
    validation_result = result_state.get("validation_result")
    retry_count = result_state.get("retry_count", 0)
    outline = result_state.get("outline")

    # 检查工作流最终结果
    if not courseware:
        logger.error("[接口] 工作流未生成课件对象")
        raise JsonValidationError("课件生成失败：工作流未输出有效的课件数据")

    # 如果校验未通过（重试次数已耗尽），抛出异常
    if validation_result and not validation_result.is_valid:
        error_detail = "; ".join(validation_result.errors[:3])
        logger.error(
            f"[接口] 课件校验失败（已重试 {retry_count} 次）: {error_detail}"
        )
        raise JsonValidationError(
            f"课件 JSON 结构校验失败，已达到最大重试次数。问题: {error_detail}"
        )

    # 获取配置中的模型信息（用于响应展示）
    settings = get_settings()

    # 从大纲获取课件标题，如果没有则使用请求主题
    courseware_title = outline.title if outline else request.topic
    slide_count = len(courseware.slides)

    logger.info(
        f"[接口] 课件生成成功: title={courseware_title}, "
        f"slides={slide_count}, retries={retry_count}"
    )

    # 构建成功响应（使用 by_alias=True 确保输出 camelCase 字段）
    response_data = GenerateResponse(
        courseware=courseware,
        message=f"课件《{courseware_title}》生成成功，共 {slide_count} 页"
        + (f"（经过 {retry_count} 次修正）" if retry_count > 0 else ""),
        generated_page_count=slide_count,
        model=settings.openai_model,
    )

    return ApiResponse(
        code="SUCCESS",
        message="课件生成成功",
        data=response_data,
    ).model_dump(by_alias=True, exclude_none=True)


@router.get(
    "/health",
    response_model=ApiResponse[Dict[str, Any]],
    status_code=status.HTTP_200_OK,
    summary="健康检查",
    description="检查服务运行状态和大模型配置是否就绪。",
)
async def health_check() -> Dict[str, Any]:
    """
    健康检查接口

    返回服务当前运行状态，包括：
    - 服务是否正常运行
    - 大模型配置是否完整
    - 当前使用的模型名称

    Returns:
        统一包装的 ApiResponse，data 字段包含状态信息
    """
    settings = get_settings()

    # 检查大模型配置
    config_error = settings.validate_llm_config()

    status_info = {
        "status": "healthy" if not config_error else "unhealthy",
        "env": settings.env,
        "model": settings.openai_model,
        "model_ready": config_error is None,
        "config_error": config_error,
    }

    logger.debug(f"[接口] 健康检查: {status_info['status']}")

    return ApiResponse(
        code="SUCCESS",
        message="服务运行正常" if not config_error else f"配置异常: {config_error}",
        data=status_info,
    ).model_dump()
