"""
接口请求/响应数据模型

定义 HTTP 接口的入参和出参结构，以及 LangGraph 工作流中的中间状态模型。
所有模型均继承自 Pydantic BaseModel，支持自动校验和文档生成。
"""

from typing import Any, Dict, Generic, List, Optional, TypeVar

from pydantic import BaseModel, Field

from app.models.courseware import Courseware


# ==========================================
# 通用响应包装
# ==========================================

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """
    统一 API 响应包装器

    所有接口无论成功失败，都返回此结构，前端可按统一格式解析。
    """

    # 业务状态码："SUCCESS" 表示成功，其他表示各类错误
    code: str = Field(default="SUCCESS", description="业务状态码")

    # 提示信息
    message: str = Field(default="操作成功", description="提示信息")

    # 响应数据，泛型类型
    data: Optional[T] = Field(default=None, description="响应数据")


# ==========================================
# 课件生成接口模型
# ==========================================

class GenerateRequest(BaseModel):
    """
    课件生成请求参数

    前端调用 /api/v1/courseware/generate 接口时传入的参数。
    """

    # 课件主题/标题（核心输入）
    topic: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="课件主题，例如：'初中物理 - 光的折射'"
    )

    # 适用年级
    grade: Optional[str] = Field(
        default=None,
        description="适用年级，例如：'七年级'、'高一'、'大学一年级'"
    )

    # 学科
    subject: Optional[str] = Field(
        default=None,
        description="学科，例如：'物理'、'数学'、'英语'"
    )

    # 期望页数
    page_count: Optional[int] = Field(
        default=None,
        ge=1,
        le=50,
        description="期望生成的页数，默认由模型自动决定"
    )

    # 视觉风格
    style: Optional[str] = Field(
        default=None,
        description="视觉风格，例如：'简约商务'、'活泼卡通'、'学术严谨'、'科技未来'"
    )

    # 额外要求/备注
    requirements: Optional[str] = Field(
        default=None,
        max_length=2000,
        description="额外要求，例如：'需要包含3个互动练习题'、'每页都要有配图'"
    )


class GenerateResponse(BaseModel):
    """
    课件生成成功响应数据

    包含生成的完整课件数据和生成摘要信息。
    其中 courseware 字段严格对齐 schema.ts 的 GenerateCoursewareResponse 结构。
    """

    # 生成的课件对象，对齐 schema.ts 中的 GenerateCoursewareResponse
    courseware: Courseware = Field(description="生成的课件数据")

    # 生成摘要
    message: str = Field(default="课件生成成功", description="生成摘要信息")

    # 实际生成的页数
    generated_page_count: int = Field(description="实际生成的页数")

    # 使用的模型名称
    model: Optional[str] = Field(default=None, description="使用的模型名称")


# ==========================================
# LangGraph 工作流中间状态模型
# ==========================================

class ParsedIntent(BaseModel):
    """
    意图解析结果

    由 parse_intent_node 节点输出，标准化用户输入。
    """

    # 课件主题
    topic: str = Field(description="课件主题")

    # 年级
    grade: Optional[str] = Field(default=None, description="年级")

    # 学科
    subject: Optional[str] = Field(default=None, description="学科")

    # 页数
    page_count: int = Field(default=5, ge=1, le=50, description="页数")

    # 风格
    style: str = Field(default="简约商务", description="视觉风格")

    # 额外要求
    requirements: Optional[str] = Field(default=None, description="额外要求")


class PageOutline(BaseModel):
    """
    单页大纲

    描述课件某一页的内容规划。
    """

    # 页面序号，从 1 开始
    page_number: int = Field(description="页面序号")

    # 页面标题
    title: str = Field(description="页面标题")

    # 页面内容要点（用于指导详细内容生成）
    key_points: List[str] = Field(default_factory=list, description="内容要点")

    # 建议包含的元素类型：text、shape、image
    suggested_elements: List[str] = Field(
        default_factory=list,
        description="建议包含的元素类型"
    )


class CoursewareOutline(BaseModel):
    """
    课件大纲

    由 generate_outline_node 节点输出，定义整个课件的页面结构。
    """

    # 课件标题
    title: str = Field(description="课件标题")

    # 课件描述
    description: Optional[str] = Field(default=None, description="课件描述")

    # 主题风格
    theme: str = Field(default="education", description="主题风格")

    # 页面大纲列表
    pages: List[PageOutline] = Field(default_factory=list, description="页面大纲列表")


class PageContent(BaseModel):
    """
    单页详细内容

    由 generate_page_content_node 节点输出，
    包含一页的文本内容、布局建议和视觉描述。
    """

    # 页面序号
    page_number: int = Field(description="页面序号")

    # 页面标题
    title: str = Field(description="页面标题")

    # 页面主要内容（HTML/Markdown 格式，后续转换为元素）
    content: str = Field(description="页面主要内容")

    # 布局建议：标题在上方、左右分栏、居中强调等
    layout_hint: Optional[str] = Field(default=None, description="布局建议")

    # 建议的背景颜色或风格
    background_hint: Optional[str] = Field(default=None, description="背景建议")


class PageContentList(BaseModel):
    """
    页面内容列表

    由 generate_page_content_node 节点输出，
    包含所有页面的详细内容。
    """

    # 页面内容列表
    pages: List[PageContent] = Field(default_factory=list, description="页面内容列表")


class ValidationResult(BaseModel):
    """
    JSON 校验结果

    由 validate_json_node 节点输出，标识转换后的 JSON 是否合格。
    """

    # 是否通过校验
    is_valid: bool = Field(description="是否通过校验")

    # 错误信息列表（未通过时填写）
    errors: List[str] = Field(default_factory=list, description="错误信息列表")

    # 改进建议（用于 retry 节点指导修正）
    suggestions: Optional[str] = Field(default=None, description="改进建议")
