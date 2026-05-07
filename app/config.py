"""
全局配置管理模块

使用 Pydantic Settings 从 .env 文件加载环境变量配置，
支持类型校验、默认值和多环境切换。
"""

from functools import lru_cache
from typing import List, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    应用全局配置类

    所有配置项均可通过环境变量或 .env 文件设置，
    环境变量名与类属性名一致（不区分大小写）。
    """

    # Pydantic Settings 配置：指定 .env 文件编码和加载行为
    model_config = SettingsConfigDict(
        env_file=".env",           # 自动加载项目根目录下的 .env 文件
        env_file_encoding="utf-8",  # .env 文件编码
        extra="ignore",            # 忽略未定义的环境变量，避免报错
    )

    # ------------------
    # 大模型配置
    # ------------------

    # API Key：调用大模型服务的身份凭证（必填）
    openai_api_key: str = ""

    # API 基础地址：兼容 OpenAI 格式的第三方服务可修改此地址
    # 例如 DeepSeek: https://api.deepseek.com/v1
    # 例如 通义千问: https://dashscope.aliyuncs.com/compatible-mode/v1
    openai_api_base: str = "https://api.openai.com/v1"

    # 模型名称：具体使用的模型标识
    # 例如 gpt-4o, gpt-4o-mini, deepseek-chat, qwen-max
    openai_model: str = "gpt-4o-mini"

    # 模型温度参数：控制输出随机性，范围 0.0 ~ 2.0
    # 0.0 表示最确定，2.0 表示最有创意
    model_temperature: float = 0.7

    # 最大重试次数：LangGraph 工作流中校验失败后的自动重试上限
    max_retries: int = 3

    # ------------------
    # 服务配置
    # ------------------

    # 服务监听端口
    port: int = 8000

    # 服务监听地址，0.0.0.0 表示监听所有网卡
    host: str = "0.0.0.0"

    # 运行环境：development（开发）/ production（生产）
    env: str = "development"

    # 日志级别：DEBUG / INFO / WARNING / ERROR
    log_level: str = "INFO"

    # ------------------
    # CORS 跨域配置
    # ------------------

    # 允许的前端域名列表，多个用逗号分隔
    # 默认允许所有域名（开发环境），生产环境应限制为具体域名
    cors_origins: str = "*"

    # 是否允许请求携带凭证（cookies、authorization headers）
    cors_allow_credentials: bool = True

    @property
    def is_development(self) -> bool:
        """判断当前是否为开发环境"""
        return self.env.lower() == "development"

    @property
    def is_production(self) -> bool:
        """判断当前是否为生产环境"""
        return self.env.lower() == "production"

    @property
    def cors_origin_list(self) -> List[str]:
        """
        将 CORS  origins 字符串解析为列表

        例如 "http://localhost:3000,http://localhost:5173" -> ["http://localhost:3000", "http://localhost:5173"]
        """
        if self.cors_origins == "*":
            return ["*"]
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def validate_llm_config(self) -> Optional[str]:
        """
        校验大模型配置是否完整

        Returns:
            如果配置不完整，返回错误信息；否则返回 None
        """
        if not self.openai_api_key:
            return "大模型 API Key 未配置，请检查 .env 文件中的 OPENAI_API_KEY"
        if not self.openai_model:
            return "大模型名称未配置，请检查 .env 文件中的 OPENAI_MODEL"
        return None


@lru_cache()
def get_settings() -> Settings:
    """
    获取全局配置实例（单例模式）

    使用 lru_cache 装饰器确保配置只被加载一次，
    避免重复读取 .env 文件带来的性能开销。

    Returns:
        Settings 配置实例
    """
    return Settings()
