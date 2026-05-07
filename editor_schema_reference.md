<!-- 前端给定的参考规范，已内化到代码 -->
我来帮你整理一份完整的组件JSON数据和动画配置schema。先让我查看相关的类型定义和schema文件。
让我再查看动画关键帧生成逻辑，了解每种动画效果对应的实际CSS属性变化：
现在我已经掌握了所有类型定义和动画配置细节。以下是编辑器支持的全量组件JSON数据和动画配置说明，直接给AI使用：

---

## 一、完整 Document JSON Schema

```json
{
  "id": "doc-uuid",
  "name": "文档名称",
  "currentPageId": "page-uuid-1",
  "background": {
    "type": "solid",
    "color": "#ffffff"
  },
  "safeArea": {
    "top": 0,
    "right": 0,
    "bottom": 0,
    "left": 0
  },
  "pages": {
    "page-uuid-1": {
      "id": "page-uuid-1",
      "name": "页面1",
      "background": {
        "type": "gradient",
        "angle": 135,
        "stops": [
          { "offset": 0, "color": "#3b82f6" },
          { "offset": 1, "color": "#8b5cf6" }
        ]
      },
      "elements": {
        "el-text-1": {
          "id": "el-text-1",
          "type": "text",
          "name": "标题文本",
          "source": "ai",
          "x": 80,
          "y": 60,
          "width": 800,
          "height": 80,
          "rotation": 0,
          "opacity": 1,
          "visible": true,
          "parentId": null,
          "childrenIds": [],
          "text": "Hello World",
          "fontSize": 56,
          "fontFamily": "Arial, sans-serif",
          "color": "#ffffff",
          "align": "center"
        },
        "el-shape-1": {
          "id": "el-shape-1",
          "type": "shape",
          "name": "背景矩形",
          "source": "ai",
          "x": 0,
          "y": 0,
          "width": 960,
          "height": 540,
          "rotation": 0,
          "opacity": 1,
          "visible": true,
          "parentId": null,
          "childrenIds": [],
          "shapeType": "rectangle",
          "fill": "#e5e7eb",
          "stroke": "transparent",
          "strokeWidth": 0,
          "cornerRadius": 8
        },
        "el-image-1": {
          "id": "el-image-1",
          "type": "image",
          "name": "示例图片",
          "source": "ai",
          "x": 330,
          "y": 180,
          "width": 300,
          "height": 200,
          "rotation": 0,
          "opacity": 1,
          "visible": true,
          "parentId": null,
          "childrenIds": [],
          "src": "https://example.com/image.png",
          "objectFit": "cover"
        },
        "el-group-1": {
          "id": "el-group-1",
          "type": "group",
          "name": "组合",
          "source": "user",
          "x": 100,
          "y": 100,
          "width": 400,
          "height": 300,
          "rotation": 0,
          "opacity": 1,
          "visible": true,
          "parentId": null,
          "childrenIds": ["el-text-2", "el-shape-2"]
        }
      },
      "animations": {
        "anim-1": {
          "id": "anim-1",
          "elementId": "el-text-1",
          "name": "标题淡入",
          "enable": true,
          "type": "enter",
          "effect": "fadeIn",
          "startType": "click",
          "duration": 0.8,
          "delay": 0,
          "easing": "ease-out",
          "repeatCount": 0,
          "params": {
            "fromOpacity": 0,
            "toOpacity": 1
          }
        },
        "anim-2": {
          "id": "anim-2",
          "elementId": "el-image-1",
          "name": "图片飞入",
          "enable": true,
          "type": "enter",
          "effect": "flyIn",
          "startType": "afterPrev",
          "duration": 1.0,
          "delay": 0.2,
          "easing": "ease-out",
          "repeatCount": 0,
          "params": {
            "direction": "left",
            "distance": 200
          }
        }
      }
    }
  },
  "nodes": {},
  "structureItems": [
    { "type": "page", "id": "page-uuid-1" }
  ]
}
```

---

## 二、组件类型详解

### 通用基础属性（所有组件）

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `id` | string | 是 | - | 唯一标识符 |
| `type` | string | 是 | - | 组件类型：`text`/`shape`/`image`/`group` |
| `name` | string | 是 | - | 组件名称 |
| `source` | `"user" \| "ai"` | 否 | `"user"` | 来源：`ai`表示AI生成 |
| `x` | number | 是 | - | X坐标（画布左上角为原点） |
| `y` | number | 是 | - | Y坐标 |
| `width` | number | 是 | - | 宽度 |
| `height` | number | 是 | - | 高度 |
| `rotation` | number | 是 | 0 | 旋转角度（度） |
| `opacity` | number | 是 | 1 | 不透明度 0~1 |
| `visible` | boolean | 是 | true | 是否可见 |
| `parentId` | string \| null | 是 | null | 父元素ID |
| `childrenIds` | string[] | 是 | [] | 子元素ID列表 |

### 1. Text 文本组件 (`type: "text"`)

```json
{
  "type": "text",
  "text": "文本内容",
  "fontSize": 24,
  "fontFamily": "Arial, sans-serif",
  "color": "#1f2937",
  "align": "left"
}
```

| 字段 | 类型 | 必填 | 默认值 |
|------|------|------|--------|
| `text` | string | 是 | - |
| `fontSize` | number | 否 | 24 |
| `fontFamily` | string | 否 | `"Arial, sans-serif"` |
| `color` | string(hex) | 否 | `"#1f2937"` |
| `align` | `"left"\|"center"\|"right"` | 否 | `"left"` |

### 2. Shape 形状组件 (`type: "shape"`)

```json
{
  "type": "shape",
  "shapeType": "rectangle",
  "fill": "#e5e7eb",
  "stroke": "transparent",
  "strokeWidth": 0,
  "cornerRadius": 8
}
```

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `shapeType` | string | 是 | - | 见下方支持列表 |
| `fill` | string(hex) | 否 | `"#e5e7eb"` | 填充色 |
| `stroke` | string(hex) | 否 | `"transparent"` | 描边色 |
| `strokeWidth` | number | 否 | 0 | 描边宽度 |
| `cornerRadius` | number | 否 | - | 圆角半径（仅rounded-rectangle） |

**支持的 `shapeType`：**
`rectangle`, `circle`, `triangle`, `rounded-rectangle`, `line`, `arrow`, `polygon`, `star`, `pentagon`, `hexagon`, `octagon`, `star-5`, `star-6`

### 3. Image 图片组件 (`type: "image"`)

```json
{
  "type": "image",
  "src": "https://example.com/image.png",
  "objectFit": "cover"
}
```

| 字段 | 类型 | 必填 | 默认值 |
|------|------|------|--------|
| `src` | string(URL) | 是 | - |
| `objectFit` | `"cover"\|"contain"\|"fill"` | 否 | `"cover"` |

### 4. Group 组合组件 (`type: "group"`)

无额外属性，仅通过 `childrenIds` 包含子元素。

---

## 三、页面背景配置

```json
// 纯色背景
{ "type": "solid", "color": "#ffffff" }

// 渐变背景
{
  "type": "gradient",
  "angle": 135,
  "stops": [
    { "offset": 0, "color": "#3b82f6" },
    { "offset": 1, "color": "#8b5cf6" }
  ]
}

// 图片背景
{
  "type": "image",
  "src": "https://example.com/bg.jpg",
  "fit": "cover",
  "opacity": 0.5
}
```

---

## 四、动画系统全量配置

### 动画类型 (`type`)

| 值 | 说明 |
|----|------|
| `enter` | 进入动画（元素从无到有出现） |
| `emphasis` | 强调动画（元素已存在，引起注意） |
| `exit` | 退出动画（元素从有到无消失） |

### 动画效果 (`effect`)

| 类型 | 效果 | 说明 |
|------|------|------|
| **Enter** | `fadeIn` | 淡入（opacity: 0→1） |
| | `zoomIn` | 缩放进入（scale: 0→1 + fade） |
| | `slideIn` | 滑入（从指定方向滑入 + fade） |
| | `flyIn` | 飞入（slideIn的2倍距离 + fade） |
| | `rotateIn` | 旋转进入（rotate: -90°→0° + fade） |
| **Emphasis** | `pulse` | 脉冲（scale: 1→1.1→1） |
| | `shake` | 摇晃（左右晃动） |
| | `blink` | 闪烁（opacity: 1→0→1） |
| | `scale` | 缩放（从fromScale到toScale） |
| | `highlight` | 高亮（brightness滤镜闪烁） |
| **Exit** | `fadeOut` | 淡出（opacity: 1→0） |
| | `zoomOut` | 缩放退出（scale: 1→0 + fade） |
| | `slideOut` | 滑出（向指定方向滑出 + fade） |
| | `flyOut` | 飞出（slideOut的2倍距离 + fade） |
| | `rotateOut` | 旋转退出（rotate: 0°→90° + fade） |

### 触发方式 (`startType`)

| 值 | 说明 |
|----|------|
| `click` | 点击触发（默认） |
| `withPrev` | 与上一个动画同时播放 |
| `afterPrev` | 上一个动画结束后播放 |

### 缓动函数 (`easing`)

| 值 | 说明 |
|----|------|
| `linear` | 线性 |
| `ease-in` | 缓入 |
| `ease-out` | 缓出（推荐） |
| `ease-in-out` | 缓入缓出 |
| `bounce` | 弹跳 |
| `elastic` | 弹性 |

### 动画参数 (`params`)

根据 `effect` 不同，`params` 结构不同：

#### fadeIn / fadeOut
```json
{ "fromOpacity": 0, "toOpacity": 1 }
```

#### slideIn / slideOut / flyIn / flyOut
```json
{ "direction": "left", "distance": 200 }
```
- `direction`: `"left" | "right" | "up" | "down"`
- `distance`: 滑动距离（像素），`flyIn`/`flyOut`会自动×2

#### zoomIn / zoomOut / scale
```json
{ "fromScale": 0.5, "toScale": 1.5 }
```

#### rotateIn / rotateOut
```json
{ "fromAngle": -90, "toAngle": 0 }
```

#### highlight
```json
{ "brightness": 1.5 }
```

#### pulse / shake / blink
无需 `params`，效果固定。

### 完整 AnimationConfig 结构

```json
{
  "id": "anim-uuid",
  "elementId": "target-element-id",
  "name": "动画名称",
  "enable": true,
  "type": "enter",
  "effect": "fadeIn",
  "startType": "click",
  "duration": 0.8,
  "delay": 0,
  "easing": "ease-out",
  "repeatCount": 0,
  "params": {}
}
```

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `name` | string | 否 | - | 动画名称 |
| `enable` | boolean | 是 | true | 是否启用 |
| `type` | AnimationType | 是 | - | 动画类型 |
| `effect` | AnimationEffect | 是 | - | 动画效果 |
| `startType` | StartType | 是 | `click` | 触发方式 |
| `duration` | number | 是 | - | 持续时间（秒） |
| `delay` | number | 是 | 0 | 延迟时间（秒） |
| `easing` | EasingPreset | 是 | - | 缓动函数 |
| `repeatCount` | number | 是 | 0 | 重复次数（0=不重复） |
| `params` | object | 否 | - | 效果参数，见上表 |

---

## 五、给AI的生成提示规范

**画布基准：** 宽960 × 高540，左上角原点(0,0)。

**生成原则：**
1. 每个元素必须有唯一 `id`（可用 `el-{type}-{n}` 格式）
2. 坐标和尺寸必须在画布范围内（x: 0~960, y: 0~540）
3. 动画的 `elementId` 必须对应存在的元素
4. 进入动画（enter）用于元素首次出现，退出动画（exit）用于元素消失
5. 强调动画（emphasis）用于已可见的元素吸引注意
6. `startType` 建议：
   - 第一个动画用 `click`
   - 后续动画用 `afterPrev` 形成序列
   - 需要同时播放的用 `withPrev`

**示例动画序列：**
```json
"animations": {
  "anim-1": { "elementId": "el-shape-1", "type": "enter", "effect": "fadeIn", "startType": "click", "duration": 0.5 },
  "anim-2": { "elementId": "el-text-1", "type": "enter", "effect": "slideIn", "startType": "afterPrev", "duration": 0.8, "params": {"direction":"left","distance":100} },
  "anim-3": { "elementId": "el-image-1", "type": "enter", "effect": "zoomIn", "startType": "afterPrev", "duration": 0.6 }
}
```

---



---

## 你的规范现在分布在哪里

| 规范内容 | 存放位置 | 怎么维护 |
|----------|----------|----------|
| **字段定义、类型、默认值** | [`app/models/courseware.py`](file:///Users/zouyu/Desktop/practice/ai-courseware-backend/app/models/courseware.py) | 改模型代码 |
| **动画 effect/type 匹配、必填字段校验** | `courseware.py` 中的 `model_validator` | 改校验器代码 |
| **画布尺寸、布局原则、动画使用建议** | [`app/workflows/courseware_graph.py`](file:///Users/zouyu/Desktop/practice/ai-courseware-backend/app/workflows/courseware_graph.py) Prompt 中的【创作指南】段落 | 改 Prompt 里的 markdown |
| **完整 JSON Schema（自动注入）** | `Courseware.model_json_schema()` 动态生成 | 改模型后自动生成 |

---


