"""
LangGraph 课件生成工作流

使用 StateGraph 定义多节点工作流，实现课件生成的完整pipeline：
意图解析 -> 生成课件大纲 -> 生成每页详细内容 -> 转换成编辑器JSON -> 格式校验 -> 失败自动重试

工作流特点：
1. 条件分支：根据校验结果决定继续还是重试
2. 失败重试：校验不通过时自动回到转换节点，最多重试 MAX_RETRIES 次
3. 结构化输出：每个 LLM 节点都使用 Pydantic Schema 强制模型输出格式
4. 状态透明：全局状态对象贯穿整个工作流，便于调试和扩展
"""

import json
import logging
import uuid
from typing import Any, Dict, List, Literal, Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from app.config import get_settings
from app.exceptions import (
    IntentParseError,
    JsonConvertError,
    JsonValidationError,
    LLMError,
    OutlineGenerateError,
    PageContentGenerateError,
)
from app.models.courseware import (
    AnimationConfig,
    Courseware,
    Element,
    Slide,
)
from app.models.schemas import (
    CoursewareOutline,
    PageContent,
    PageContentList,
    PageOutline,
    ParsedIntent,
    ValidationResult,
)
from app.services.llm_client import ainvoke_structured, build_system_prompt

logger = logging.getLogger(__name__)

# ==========================================
# 工作流全局状态定义
# ==========================================

class GraphState(TypedDict, total=False):
    """
    LangGraph 工作流全局状态

    所有工作流节点共享此状态对象，节点通过读取和修改状态传递数据。
    total=False 表示所有字段都是可选的，节点可按需填充。
    """

    # ------------------
    # 原始用户输入（由接口层注入）
    # ------------------
    topic: str                    # 课件主题
    grade: Optional[str]          # 年级
    subject: Optional[str]        # 学科
    page_count: Optional[int]     # 期望页数
    style: Optional[str]          # 视觉风格
    requirements: Optional[str]   # 额外要求

    # ------------------
    # 工作流中间产物
    # ------------------
    intent: Optional[ParsedIntent]              # 意图解析结果
    outline: Optional[CoursewareOutline]        # 课件大纲
    page_contents: Optional[List[PageContent]]  # 每页详细内容
    courseware: Optional[Courseware]            # 最终课件 JSON

    # ------------------
    # 控制与诊断字段
    # ------------------
    validation_result: Optional[ValidationResult]  # 校验结果
    retry_count: int                               # 当前重试次数
    error_message: Optional[str]                   # 错误信息（重试耗尽后填充）


# ==========================================
# 工具函数
# ==========================================

def _generate_element_id(prefix: str = "elem") -> str:
    """生成简短的元素唯一 ID"""
    return f"{prefix}-{uuid.uuid4().hex[:6]}"


def _generate_page_id(index: int) -> str:
    """生成页面唯一 ID"""
    return f"page-{index + 1}-{uuid.uuid4().hex[:4]}"


# ==========================================
# 工作流节点函数
# ==========================================

async def parse_intent_node(state: GraphState) -> Dict[str, Any]:
    """
    节点1：意图解析

    将用户的自然语言输入标准化为结构化的意图对象。
    如果用户已提供明确的字段（如 grade、subject），则直接保留；
    如果用户只提供了模糊的 topic，则由 LLM 推断补充。

    Args:
        state: 当前工作流状态

    Returns:
        更新后的状态片段（仅返回修改的字段）
    """
    logger.info("[工作流] 执行节点: parse_intent_node")

    # 提取原始输入
    topic = state.get("topic", "")
    grade = state.get("grade")
    subject = state.get("subject")
    page_count = state.get("page_count")
    style = state.get("style")
    requirements = state.get("requirements")

    # 构建提示词
    system_prompt = build_system_prompt("教育内容意图解析专家")
    user_prompt = f"""
{system_prompt}

请分析以下用户的课件生成需求，提取并标准化关键信息：

【用户原始输入】
- 主题：{topic}
- 年级：{grade or "未指定"}
- 学科：{subject or "未指定"}
- 期望页数：{page_count or "未指定"}
- 风格：{style or "未指定"}
- 额外要求：{requirements or "无"}

【任务要求】
1. 如果年级/学科未指定，请根据主题智能推断合理的值
2. 如果页数未指定，请根据主题复杂度推断（通常 5~15 页）
3. 如果风格未指定，默认为 "教育简约"
4. 将用户的模糊需求整理为清晰、结构化的意图描述

【输出格式】
严格按照 ParsedIntent Schema 返回 JSON。
"""

    try:
        intent = await ainvoke_structured(user_prompt, ParsedIntent, temperature=0.3)
        logger.info(f"[工作流] 意图解析完成: topic={intent.topic}, pages={intent.page_count}")
        return {"intent": intent}
    except LLMError as exc:
        logger.error(f"[工作流] 意图解析失败: {exc}")
        raise IntentParseError(f"意图解析失败: {exc.message}")


async def generate_outline_node(state: GraphState) -> Dict[str, Any]:
    """
    节点2：生成课件大纲

    根据解析后的意图，生成课件的页面结构大纲。
    每页包含标题、内容要点和建议的元素类型。

    Args:
        state: 当前工作流状态

    Returns:
        更新后的状态片段
    """
    logger.info("[工作流] 执行节点: generate_outline_node")

    intent = state.get("intent")
    if not intent:
        raise OutlineGenerateError("意图解析结果缺失，无法生成大纲")

    system_prompt = build_system_prompt("课件大纲设计专家")
    user_prompt = f"""
{system_prompt}

请为以下课件需求设计详细的页面大纲：

【课件信息】
- 主题：{intent.topic}
- 年级：{intent.grade or "通用"}
- 学科：{intent.subject or "通用"}
- 目标页数：{intent.page_count}
- 视觉风格：{intent.style}
- 额外要求：{intent.requirements or "无"}

【大纲设计要求】
1. 严格按照目标页数设计（可上下浮动 1 页）
2. 每页必须包含：页面序号、页面标题、3~5 个内容要点
3. 内容要符合该年级学生的认知水平
4. 每页建议包含的元素类型（text、shape、image 的组合）
5. 大纲应有逻辑递进：引入 -> 知识点 -> 案例/练习 -> 总结

【输出格式】
严格按照 CoursewareOutline Schema 返回 JSON。
"""

    try:
        outline = await ainvoke_structured(user_prompt, CoursewareOutline, temperature=0.7)
        logger.info(f"[工作流] 大纲生成完成: {outline.title}, 共 {len(outline.pages)} 页")
        return {"outline": outline}
    except LLMError as exc:
        logger.error(f"[工作流] 大纲生成失败: {exc}")
        raise OutlineGenerateError(f"大纲生成失败: {exc.message}")


async def generate_page_content_node(state: GraphState) -> Dict[str, Any]:
    """
    节点3：生成每页详细内容

    根据课件大纲，为每一页生成详细的文本内容和布局建议。
    为了效率，一次性为所有页面生成内容。

    Args:
        state: 当前工作流状态

    Returns:
        更新后的状态片段
    """
    logger.info("[工作流] 执行节点: generate_page_content_node")

    outline = state.get("outline")
    if not outline:
        raise PageContentGenerateError("课件大纲缺失，无法生成页面内容")

    # 构建大纲摘要
    outline_summary = "\n".join(
        f"第 {p.page_number} 页: {p.title} - 要点: {', '.join(p.key_points)}"
        for p in outline.pages
    )

    system_prompt = build_system_prompt("课件内容撰写与排版专家")
    user_prompt = f"""
{system_prompt}

请为以下课件大纲的每一页撰写详细内容：

【课件主题】{outline.title}
【主题风格】{outline.theme}
【整体描述】{outline.description or '无'}

【页面大纲】
{outline_summary}

【内容撰写要求】
1. 每页内容要丰富、具体，适合在课件中展示
2. 使用 Markdown 格式组织内容（# 标题、- 列表、**粗体** 等）
3. 为每页提供布局建议，例如：
   - "标题居中 + 左右分栏"
   - "标题上方 + 三列卡片布局"
   - "全屏大图 + 底部文字叠加"
4. 提供背景建议（颜色或风格描述）
5. 确保内容适合目标年级学生的理解水平

【输出格式】
返回一个 JSON 对象，包含 pages 字段，pages 是一个数组，每个元素对应一页，包含：
- page_number: 页码
- title: 页面标题
- content: 页面详细内容（Markdown 格式）
- layout_hint: 布局建议
- background_hint: 背景建议

请确保 pages 数组的顺序和页码与大纲一致。
"""

    try:
        result = await ainvoke_structured(user_prompt, PageContentList, temperature=0.7)
        logger.info(f"[工作流] 页面内容生成完成: 共 {len(result.pages)} 页")
        return {"page_contents": result.pages}
    except LLMError as exc:
        logger.error(f"[工作流] 页面内容生成失败: {exc}")
        raise PageContentGenerateError(f"页面内容生成失败: {exc.message}")


async def convert_to_json_node(state: GraphState) -> Dict[str, Any]:
    """
    节点4：转换为编辑器标准 JSON

    将每页的详细内容转换为前端课件编辑器可直接渲染的 Courseware 结构。
    这是工作流中最关键的节点，需要精确控制元素的坐标和样式。

    如果当前是重试状态（retry_count > 0），会传入前一次的校验错误信息，
    指导 LLM 修正问题。

    Args:
        state: 当前工作流状态

    Returns:
        更新后的状态片段
    """
    logger.info("[工作流] 执行节点: convert_to_json_node")

    outline = state.get("outline")
    page_contents = state.get("page_contents")
    retry_count = state.get("retry_count", 0)
    validation_result = state.get("validation_result")

    if not outline or not page_contents:
        raise JsonConvertError("缺少大纲或页面内容，无法转换为 JSON")

    # 构建幻灯片内容摘要（使用 slide 表述，避免模型联想到旧格式 pages）
    slides_summary = "\n\n".join(
        f"【Slide {pc.page_number}: {pc.title}】\n"
        f"内容：{pc.content[:300]}...\n"
        f"布局建议：{pc.layout_hint or '默认'}\n"
        f"背景建议：{pc.background_hint or '白色'}"
        for pc in page_contents
    )

    # 如果有校验错误，加入修正指导
    retry_hint = ""
    if retry_count > 0 and validation_result and not validation_result.is_valid:
        retry_hint = f"""
【重要：这是第 {retry_count} 次重试】
上一次生成的 JSON 存在以下问题，请务必修正：
{chr(10).join(f"- {err}" for err in validation_result.errors)}

改进建议：
{validation_result.suggestions or "请仔细检查所有字段和格式要求。"}
"""

    # 动态注入 JSON Schema，避免 Prompt 中硬编码字段规范
    schema_json = json.dumps(Courseware.model_json_schema(), ensure_ascii=False, indent=2)

    system_prompt = build_system_prompt("前端课件编辑器 JSON 生成专家")
    user_prompt = f"""
{system_prompt}

【画布与布局规范】
- 画布尺寸：960 x 540 像素（16:9），坐标原点左上角 (0, 0)
- 所有元素必须在画布范围内（x + width <= 960, y + height <= 540）
- 标题区：y = 20~60, fontSize = 28~32, align = "left" 或 "center"
- 正文区：y = 80~400, fontSize = 16~20
- 配图区：通常放在右侧或底部，width = 300~400, height = 200~300
- 元素之间保持 >= 20 像素的间距

【背景配置】
每页 slide 必须通过 background 字段设置背景，禁止用 shape 模拟：
- 纯色：{{"type": "solid", "color": "#f0f9ff"}}
- 渐变：{{"type": "gradient", "angle": 135, "stops": [{{"offset": 0, "color": "#e0f2fe"}}, {{"offset": 1, "color": "#f0f9ff"}}]}}
- 图片：{{"type": "image", "src": "URL", "fit": "cover", "opacity": 0.3}}


【动画使用原则】
- 为关键元素添加入场动画（type="enter"）
- 请严格按以下规则选择 startType：
  1. 无先后依赖、独立展示的元素，统一使用 click；
  2. 存在严格逻辑先后、必须按固定序列逐个入场的少量内容，可使用 afterPrev，禁止大面积、整页滥用；
  3. 同模块成套元素（同卡片/同容器/同组图文）需要同步入场的，使用 withPrev；
通用原则：
优先使用 click；同模块成套优先用 withPrev；严格限制 afterPrev 仅做少量串行叙事使用，禁止随意乱用、混用。
- duration 建议 0.5~1.0 秒，easing 推荐 "ease-out"
- effect 定义的是动画动作类型，必须与 type 匹配：
  - enter 可用：fadeIn, zoomIn, slideIn, flyIn, rotateIn, bounceIn
  - emphasis 可用：pulse, shake, blink, scale, highlight, bounce
  - exit 可用：fadeOut, zoomOut, slideOut, flyOut, rotateOut, bounceOut
- easing 定义的是动画速度曲线，与 effect 完全不同，可选值：linear, ease-in, ease-out, ease-in-out, bounce, elastic

【输出要求】
- 顶层字段只能是 slides（数组），禁止输出 pages、title、description、theme 等字段
- 所有字段名必须使用 camelCase
- 建议为每个元素生成唯一 id（如 el-text-1, el-shape-1）
- ⚠️ 所有图片资源（image 元素的 src）必须返回 Base64 编码字符串，禁止返回任何 URL

【数据结构 JSON Schema】
{schema_json}

【待转换的课件内容】
{slides_summary}

{retry_hint}
"""

    try:
        courseware = await ainvoke_structured(user_prompt, Courseware, temperature=0.4)
        slide_count = len(courseware.slides)

        # 如果 LLM 返回的 slides 为空，可能是模型没有正确理解新结构
        if slide_count == 0:
            logger.error("[工作流] JSON 转换失败: LLM 返回的 slides 为空列表")
            raise JsonConvertError(
                "JSON 转换失败: LLM 未生成有效的 slides 数据，"
                "请检查模型输出是否包含正确的 slides 数组"
            )

        logger.info(
            f"[工作流] JSON 转换完成: 共 {slide_count} 页, "
            f"第 {retry_count} 次尝试"
        )
        return {"courseware": courseware}
    except LLMError as exc:
        logger.error(f"[工作流] JSON 转换失败: {exc}")
        raise JsonConvertError(f"JSON 转换失败: {exc.message}")


async def validate_json_node(state: GraphState) -> Dict[str, Any]:
    """
    节点5：JSON 业务规则校验

    对 convert_to_json_node 生成的 Courseware 进行业务规则校验。
    注意：结构校验（字段类型、必填项、枚举值、动画 type/effect 匹配、
    元素类型特定字段等）已由 Pydantic 模型在解析时自动完成，
    此处只保留模型无法表达的业务规则。

    Args:
        state: 当前工作流状态

    Returns:
        更新后的状态片段（validation_result 字段）
    """
    logger.info("[工作流] 执行节点: validate_json_node")

    courseware = state.get("courseware")
    if not courseware:
        return {
            "validation_result": ValidationResult(
                is_valid=False,
                errors=["courseware 对象缺失"],
                suggestions="请检查 convert_to_json_node 是否正确执行。",
            )
        }

    errors: List[str] = []

    # 规则1：课件必须有 slides
    if not courseware.slides:
        errors.append("课件 slides 不能为空列表")

    # 规则2：页面业务规则校验
    for slide_idx, slide in enumerate(courseware.slides):
        slide_prefix = f"第 {slide_idx + 1} 页"
        if not slide.title:
            errors.append(f"{slide_prefix}: title 不能为空")
        if not slide.elements:
            errors.append(f"{slide_prefix}: elements 不能为空列表（每页至少应有一个元素）")

        # ID 唯一性校验（页面内）
        elem_ids = [e.id for e in slide.elements if e.id]
        if len(elem_ids) != len(set(elem_ids)):
            errors.append(f"{slide_prefix}: 存在重复的元素 id")

        # 规则3：画布范围校验（模型无法表达的业务约束）
        for elem_idx, elem in enumerate(slide.elements):
            elem_prefix = f"{slide_prefix} 第 {elem_idx + 1} 个元素"
            if elem.x + elem.width > 960:
                errors.append(
                    f"{elem_prefix}: 元素右侧 ({elem.x + elem.width}) 超出画布宽度 960"
                )
            if elem.y + elem.height > 540:
                errors.append(
                    f"{elem_prefix}: 元素底部 ({elem.y + elem.height}) 超出画布高度 540"
                )

    # 构建校验结果
    is_valid = len(errors) == 0
    result = ValidationResult(
        is_valid=is_valid,
        errors=errors,
        suggestions=None if is_valid else _build_suggestions(errors),
    )

    if is_valid:
        logger.info("[工作流] JSON 校验通过")
    else:
        logger.warning(f"[工作流] JSON 校验失败: 发现 {len(errors)} 个问题")
        for err in errors[:5]:
            logger.warning(f"  - {err}")
        if len(errors) > 5:
            logger.warning(f"  ... 还有 {len(errors) - 5} 个问题")

    return {"validation_result": result}


def _build_suggestions(errors: List[str]) -> str:
    """根据错误列表生成改进建议"""
    suggestions = []
    if any("title 不能为空" in e for e in errors):
        suggestions.append("请确保每个 slide 都有 title 字段。")
    if any("elements 不能为空" in e for e in errors):
        suggestions.append("请确保每个 slide 至少包含一个元素。")
    if any("超出画布" in e for e in errors):
        suggestions.append("请确保所有元素在 960x540 画布范围内（x + width <= 960, y + height <= 540）。")
    if any("重复的元素 id" in e for e in errors):
        suggestions.append("请确保同一页面内所有元素的 id 唯一。")

    if not suggestions:
        suggestions.append("请根据错误列表逐项修正，确保数据结构完整。")

    return "\n".join(f"{i + 1}. {s}" for i, s in enumerate(suggestions))


async def retry_node(state: GraphState) -> Dict[str, Any]:
    """
    节点6：重试准备

    当校验失败且未超过最大重试次数时，此节点被触发。
    主要作用是更新重试计数，并保留校验错误信息供 convert_to_json_node 使用。

    Args:
        state: 当前工作流状态

    Returns:
        更新后的状态片段（retry_count + 1）
    """
    retry_count = state.get("retry_count", 0)
    new_retry_count = retry_count + 1

    logger.info(f"[工作流] 执行节点: retry_node (第 {new_retry_count} 次重试)")

    return {"retry_count": new_retry_count}


# ==========================================
# 条件分支路由函数
# ==========================================

def route_after_validation(state: GraphState) -> Literal["retry", "end"]:
    """
    校验后的条件路由函数

    根据 validate_json_node 的校验结果和当前重试次数，
    决定工作流的下一步走向。

    Returns:
        "retry": 校验失败且未超过最大重试次数，进入重试流程
        "end": 校验通过或重试次数已耗尽，结束工作流
    """
    validation_result = state.get("validation_result")
    retry_count = state.get("retry_count", 0)
    settings = get_settings()
    max_retries = settings.max_retries

    # 校验通过，直接结束
    if validation_result and validation_result.is_valid:
        logger.info("[工作流] 校验通过，工作流结束")
        return "end"

    # 校验失败，检查是否还有重试机会
    if retry_count < max_retries:
        logger.info(f"[工作流] 校验失败，准备第 {retry_count + 1} 次重试（最多 {max_retries} 次）")
        return "retry"

    # 重试次数已耗尽
    logger.error(f"[工作流] 校验失败，已达到最大重试次数 ({max_retries})，工作流结束")
    return "end"


# ==========================================
# 工作流构建函数
# ==========================================

def build_courseware_graph() -> StateGraph:
    """
    构建并返回课件生成工作流图

    工作流节点连接顺序：
    START -> parse_intent_node -> generate_outline_node -> generate_page_content_node
    -> convert_to_json_node -> validate_json_node

    validate_json_node 后的条件分支：
    - 校验通过 -> END
    - 校验失败 + 有重试次数 -> retry_node -> convert_to_json_node (循环)
    - 校验失败 + 无重试次数 -> END

    Returns:
        编译后的 StateGraph 工作流实例
    """
    # 创建工作流图，指定状态类型
    workflow = StateGraph(GraphState)

    # 注册所有节点
    workflow.add_node("parse_intent_node", parse_intent_node)
    workflow.add_node("generate_outline_node", generate_outline_node)
    workflow.add_node("generate_page_content_node", generate_page_content_node)
    workflow.add_node("convert_to_json_node", convert_to_json_node)
    workflow.add_node("validate_json_node", validate_json_node)
    workflow.add_node("retry_node", retry_node)

    # 定义节点连接（顺序执行的主流程）
    workflow.add_edge(START, "parse_intent_node")
    workflow.add_edge("parse_intent_node", "generate_outline_node")
    workflow.add_edge("generate_outline_node", "generate_page_content_node")
    workflow.add_edge("generate_page_content_node", "convert_to_json_node")
    workflow.add_edge("convert_to_json_node", "validate_json_node")

    # 定义校验后的条件分支
    workflow.add_conditional_edges(
        "validate_json_node",
        route_after_validation,
        {
            "retry": "retry_node",   # 校验失败且可重试 -> 进入重试节点
            "end": END,              # 校验通过或重试耗尽 -> 结束工作流
        },
    )

    # 重试节点执行后，回到转换节点重新生成 JSON
    workflow.add_edge("retry_node", "convert_to_json_node")

    # 编译工作流图
    compiled_graph = workflow.compile()
    logger.info("[工作流] 课件生成工作流编译完成")

    return compiled_graph


# 全局单例：编译后的工作流实例
courseware_graph = build_courseware_graph()
