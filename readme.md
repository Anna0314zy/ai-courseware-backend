项目启动步骤如下：

## 1. 配置环境变量

```bash
cd /Users/zouyu/Desktop/practice/ai-courseware-backend

# 复制模板
cp .env.example .env

# 编辑 .env，填入你的大模型 API Key
# 必须填：OPENAI_API_KEY
# 可选改：OPENAI_API_BASE（换 DeepSeek/通义千问时改）、OPENAI_MODEL
```

## 2. 启动服务

```bash
# 激活虚拟环境
source venv/bin/activate

# 方式一：推荐（开发热重载）
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 方式二：直接运行 main.py
python app/main.py
```

## 3. 验证启动

服务启动后会输出：

```
AI 课件生成服务启动
环境: development
模型: gpt-4o-mini
API Base: https://api.openai.com/v1
最大重试次数: 3
Uvicorn running on http://0.0.0.0:8000
```

然后访问：

| 地址 | 说明 |
|------|------|
| [http://localhost:8000/docs](http://localhost:8000/docs) | Swagger API 文档 |
| [http://localhost:8000/api/v1/courseware/health](http://localhost:8000/api/v1/courseware/health) | 健康检查 |

## 注意事项

- 如果没有配置 `OPENAI_API_KEY`，服务能启动，但调用生成接口会报错
- 换 **DeepSeek** 模型时：`.env` 中 `OPENAI_API_BASE=https://api.deepseek.com/v1`，`OPENAI_MODEL=deepseek-chat`
- 换 **通义千问** 时：`.env` 中 `OPENAI_API_BASE=https://dashscope.aliyuncs.com/compatible-mode/v1`，`OPENAI_MODEL=qwen-max`