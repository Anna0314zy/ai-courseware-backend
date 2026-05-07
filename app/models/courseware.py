"""
课件编辑器标准数据结构

本模块定义了与前端课件编辑器画布对齐的 Pydantic 数据模型，
大模型生成的 JSON 必须严格符合这些结构，才能被前端直接渲染。

设计原则：
1. 严格对齐 schema.ts 中的 Backend Data Contract，字段名使用 camelCase（通过 alias 实现）。
2. 扁平化字段设计：避免复杂的 Union + Discriminator 模式，
   降低 LLM 结构化输出的失败率。
3. 默认值填充：所有可选字段都有合理默认值，确保前端安全访问。
4. 坐标系统：以左上角为原点 (0, 0)，单位像素，画布尺寸 960 x 540。
5. 模型自校验：通过 Pydantic model_validator 在解析时自动校验业务规则，
   减少下游手写校验的重复劳动。
"""

from typing import Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator


# ==========================================
# 类型别名
# ==========================================

AnimationType = Literal["enter", "emphasis", "exit"]

AnimationEffect = Literal[
    "fadeIn", "zoomIn", "slideIn", "flyIn", "rotateIn", "bounceIn",
    "pulse", "shake", "blink", "scale", "highlight", "bounce",
    "fadeOut", "zoomOut", "slideOut", "flyOut", "rotateOut", "bounceOut",
]

StartType = Literal["click", "withPrev", "afterPrev"]

EasingPreset = Literal["linear", "ease-in", "ease-out", "ease-in-out", "bounce", "elastic"]

SlideDirection = Literal["left", "right", "up", "down"]

ElementType = Literal["text", "shape", "image", "group"]

BackgroundType = Literal["solid", "gradient", "image"]


# ==========================================
# 背景配置模型
# ==========================================

class PageBackground(BaseModel):
    """
    页面背景配置

    对齐 schema.ts 中的 PageBackground。
    支持纯色、渐变、图片三种背景类型。
    """

    model_config = ConfigDict(populate_by_name=True)

    type: BackgroundType = Field(alias="type")
    color: Optional[str] = Field(default=None, alias="color")
    angle: Optional[int] = Field(default=None, alias="angle")
    stops: Optional[List[Dict[str, Any]]] = Field(default=None, alias="stops")
    src: Optional[str] = Field(default=None, alias="src")
    fit: Optional[Literal["cover", "contain", "fill"]] = Field(default=None, alias="fit")
    opacity: Optional[float] = Field(default=None, alias="opacity")

    @model_validator(mode="after")
    def check_background_fields(self):
        if self.type == "solid" and not self.color:
            raise ValueError("solid 背景必须提供 color 字段")
        if self.type == "gradient" and (self.angle is None or not self.stops):
            raise ValueError("gradient 背景必须提供 angle 和 stops 字段")
        if self.type == "image" and not self.src:
            raise ValueError("image 背景必须提供 src 字段")
        return self


# ==========================================
# 动画配置模型
# ==========================================

class AnimationConfig(BaseModel):
    """
    元素动画配置

    对齐 schema.ts 中的 BackendAnimationConfig。
    采用扁平化设计，通过 type + effect 组合标识具体动画。
    """

    model_config = ConfigDict(populate_by_name=True)

    name: Optional[str] = Field(default=None, alias="name")
    type: AnimationType = Field(alias="type")
    effect: AnimationEffect = Field(alias="effect")
    start_type: StartType = Field(default="click", alias="startType")
    duration: float = Field(alias="duration")
    delay: float = Field(default=0, alias="delay")
    easing: EasingPreset = Field(default="ease-out", alias="easing")
    repeat_count: int = Field(default=0, alias="repeatCount")
    params: Optional[Dict[str, Any]] = Field(default=None, alias="params")

    @model_validator(mode="after")
    def check_effect_matches_type(self):
        effect_map = {
            "enter": {"fadeIn", "zoomIn", "slideIn", "flyIn", "rotateIn", "bounceIn"},
            "emphasis": {"pulse", "shake", "blink", "scale", "highlight", "bounce"},
            "exit": {"fadeOut", "zoomOut", "slideOut", "flyOut", "rotateOut", "bounceOut"},
        }
        valid_effects = effect_map.get(self.type, set())
        if self.effect not in valid_effects:
            raise ValueError(f"动画类型 '{self.type}' 不支持 effect '{self.effect}'")
        return self


# ==========================================
# 元素模型
# ==========================================

class Element(BaseModel):
    """
    画布元素统一模型

    对齐 schema.ts 中的 BackendElement。
    采用扁平化设计，包含所有元素类型可能用到的字段，
    通过 type 字段区分具体元素类型。
    """

    model_config = ConfigDict(populate_by_name=True)

    # ------------------
    # 通用属性（所有元素都有）
    # ------------------

    id: Optional[str] = Field(default=None, alias="id")
    name: Optional[str] = Field(default=None, alias="name")

    x: float = Field(alias="x")
    y: float = Field(alias="y")
    width: float = Field(alias="width")
    height: float = Field(alias="height")

    rotation: float = Field(default=0, alias="rotation")
    opacity: float = Field(default=1, alias="opacity")
    visible: bool = Field(default=True, alias="visible")
    parent_id: Optional[str] = Field(default=None, alias="parentId")
    children_ids: List[str] = Field(default_factory=list, alias="childrenIds")

    source: Optional[Literal["user", "ai"]] = Field(default=None, alias="source")
    animations: Optional[List[AnimationConfig]] = Field(default=None, alias="animations")

    # ------------------
    # 类型标识
    # ------------------

    type: ElementType = Field(alias="type")

    # ------------------
    # 文本元素特有属性（type == "text" 时必填）
    # ------------------

    text: Optional[str] = Field(default=None, alias="text")
    font_size: Optional[int] = Field(default=24, alias="fontSize")
    font_family: Optional[str] = Field(default="Arial, sans-serif", alias="fontFamily")
    color: Optional[str] = Field(default="#1f2937", alias="color")
    align: Optional[str] = Field(default="left", alias="align")

    # ------------------
    # 形状元素特有属性（type == "shape" 时必填）
    # ------------------

    shape_type: Optional[str] = Field(default=None, alias="shapeType")
    fill: Optional[str] = Field(default="#e5e7eb", alias="fill")
    stroke: Optional[str] = Field(default="transparent", alias="stroke")
    stroke_width: Optional[float] = Field(default=0, alias="strokeWidth")
    corner_radius: Optional[float] = Field(default=None, alias="cornerRadius")

    # ------------------
    # 图片元素特有属性（type == "image" 时必填）
    # ------------------

    src: Optional[str] = Field(default=None, alias="src")
    object_fit: Optional[str] = Field(default="cover", alias="objectFit")

    @model_validator(mode="after")
    def check_type_specific_fields(self):
        if self.type == "text" and (not self.text or not self.text.strip()):
            raise ValueError("text 类型元素必须提供 text 字段")
        if self.type == "shape" and not self.shape_type:
            raise ValueError("shape 类型元素必须提供 shapeType 字段")
        if self.type == "image" and not self.src:
            raise ValueError("image 类型元素必须提供 src 字段")
        return self


# ==========================================
# 页面与课件模型
# ==========================================

class Slide(BaseModel):
    """
    课件单页模型

    对齐 schema.ts 中的 BackendSlide。
    """

    model_config = ConfigDict(populate_by_name=True)

    id: Optional[str] = Field(default=None, alias="id")
    name: Optional[str] = Field(default=None, alias="name")
    title: str = Field(alias="title")
    background: Optional[PageBackground] = Field(default=None, alias="background")
    elements: List[Element] = Field(default_factory=list, alias="elements")


class Courseware(BaseModel):
    """
    课件根模型

    对齐 schema.ts 中的 GenerateCoursewareResponse。
    整个课件的顶层数据结构，前端接收到此 JSON 后可直接加载到画布中渲染。
    """

    model_config = ConfigDict(populate_by_name=True)

    slides: List[Slide] = Field(default_factory=list, alias="slides")
