"""
课件生成接口路由

提供课件生成相关的 HTTP API 接口，包括：
1. POST /generate：接收用户课件生成需求，异步调用 LangGraph 工作流，返回生成的课件 JSON
2. POST /generate/stream：同上，但通过 SSE 推送各节点完成进度，最后一条事件返回完整结果
3. GET /health：服务健康检查

所有接口返回统一的 ApiResponse 包装格式，前端可按统一方式解析。
"""

import json
import logging
from typing import Any, AsyncIterator, Dict, Iterator, Tuple

from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse

from app.config import get_settings
from app.exceptions import CoursewareGenError, JsonValidationError
from app.models.schemas import ApiResponse, GenerateRequest, GenerateResponse
from app.workflows.courseware_graph import courseware_graph

logger = logging.getLogger(__name__)

# 创建路由实例，前缀由主应用在挂载时指定
router = APIRouter()

# LangGraph 节点名 -> 前端可展示的简要步骤名（与 generate/stream SSE 事件对应）
WORKFLOW_NODE_LABELS: Dict[str, str] = {
    "parse_intent_node": "意图解析",
    "generate_outline_node": "生成大纲",
    "generate_page_content_node": "撰写页面内容",
    "convert_to_json_node": "生成课件 JSON",
    "validate_json_node": "校验格式",
    "retry_node": "修正并重试",
}


def _initial_state_from_request(request: GenerateRequest) -> Dict[str, Any]:
    """由 HTTP 请求构造 LangGraph 初始状态。"""
    return {
        "topic": request.topic,
        "grade": request.grade,
        "subject": request.subject,
        "page_count": request.page_count,
        "style": request.style,
        "requirements": request.requirements,
        "retry_count": 0,
        "error_message": None,
        "intent": None,
        "outline": None,
        "page_contents": None,
        "courseware": None,
        "validation_result": None,
    }


def _build_success_api_payload(
    result_state: Dict[str, Any], request: GenerateRequest
) -> Dict[str, Any]:
    """
    从工作流结束状态构造与 POST /generate 一致的成功响应体（dict）。
    状态不完整或校验失败时抛出 JsonValidationError。
    """
    courseware = result_state.get("courseware")
    validation_result = result_state.get("validation_result")
    retry_count = result_state.get("retry_count", 0)
    outline = result_state.get("outline")

    if not courseware:
        logger.error("[接口] 工作流未生成课件对象")
        raise JsonValidationError("课件生成失败：工作流未输出有效的课件数据")

    if validation_result and not validation_result.is_valid:
        error_detail = "; ".join(validation_result.errors[:3])
        logger.error(
            f"[接口] 课件校验失败（已重试 {retry_count} 次）: {error_detail}"
        )
        raise JsonValidationError(
            f"课件 JSON 结构校验失败，已达到最大重试次数。问题: {error_detail}"
        )

    settings = get_settings()
    courseware_title = outline.title if outline else request.topic
    slide_count = len(courseware.slides)

    logger.info(
        f"[接口] 课件生成成功: title={courseware_title}, "
        f"slides={slide_count}, retries={retry_count}"
    )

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


def _sse_dict(payload: Dict[str, Any]) -> str:
    """单条 SSE：`data: <json>\\n\\n`"""
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _iter_updates_from_astream_chunk(
    chunk: Any,
) -> Iterator[Tuple[str, Dict[str, Any]]]:
    """
    解析 LangGraph astream(stream_mode='updates') 的单次产出。

    - v1：通常为 ``{ node_name: partial_state, ... }``
    - v2：可能为 ``{"type": "updates", "data": { ... }}``
    """
    data: Dict[str, Any]
    if isinstance(chunk, dict) and chunk.get("type") == "updates" and "data" in chunk:
        raw = chunk["data"]
        data = raw if isinstance(raw, dict) else {}
    elif isinstance(chunk, dict):
        data = chunk
    else:
        return

    for node_name, patch in data.items():
        if not isinstance(node_name, str) or node_name.startswith("__"):
            continue
        if isinstance(patch, dict):
            yield node_name, patch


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

    initial_state = _initial_state_from_request(request)
    result_state = await courseware_graph.ainvoke(initial_state)

    return _build_success_api_payload(result_state, request)


@router.post(
    "/generate/stream",
    summary="流式生成课件（SSE）",
    description=(
        "与 POST /generate 相同的工作流，但通过 Server-Sent Events 推送进度："
        "每完成一个 LangGraph 节点会收到一条 type=node 的事件，全部完成后收到 type=done，"
        "data 字段与 POST /generate 的响应体一致。失败时为 type=error。"
    ),
)
async def generate_courseware_stream(request: GenerateRequest) -> StreamingResponse:
    """
    流式课件生成（SSE）

    前端建议使用 fetch + ReadableStream 解析 text/event-stream，或用 EventSource（仅 GET 时需改用查询参数，不推荐）。
    事件格式：每条为 ``data: <JSON>\\n\\n``。

    - ``{"type": "start", "topic": "..."}``：开始执行
    - ``{"type": "node", "node": "parse_intent_node", "label": "意图解析"}``：某节点执行完毕
    - ``{"type": "done", "data": { ... ApiResponse 与 /generate 相同 ... }}``：成功结束
    - ``{"type": "error", "code": "...", "message": "..."}``：失败
    """

    async def event_stream() -> AsyncIterator[str]:
        try:
            initial_state = _initial_state_from_request(request)
            yield _sse_dict({"type": "start", "topic": request.topic})

            merged: Dict[str, Any] = dict(initial_state)
            async for chunk in courseware_graph.astream(
                initial_state,
                stream_mode="updates",
            ):
                for node_name, patch in _iter_updates_from_astream_chunk(chunk):
                    merged.update(patch)
                    label = WORKFLOW_NODE_LABELS.get(node_name, node_name)
                    yield _sse_dict(
                        {
                            "type": "node",
                            "node": node_name,
                            "label": label,
                        }
                    )

            payload = _build_success_api_payload(merged, request)
            yield _sse_dict({"type": "done", "data": payload})
        except CoursewareGenError as exc:
            logger.warning(
                f"[接口] 流式生成业务异常: code={exc.code}, message={exc.message}"
            )
            yield _sse_dict(
                {
                    "type": "error",
                    "code": exc.code,
                    "message": exc.message,
                }
            )
        except Exception as exc:
            logger.exception("[接口] 流式课件生成未处理异常")
            yield _sse_dict(
                {
                    "type": "error",
                    "code": "INTERNAL_ERROR",
                    "message": str(exc),
                }
            )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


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
