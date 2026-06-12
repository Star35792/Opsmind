# 用户自定义 API 配置方案

## 概览

本文档设计用户自定义 LLM API 的配置方案，支持用户接入自己的 LLM 提供商（OpenAI、Claude、本地模型等），实现最大灵活性。

## 架构设计

```
┌─────────────────────────────────────────────────────────────┐
│                    用户配置层                                │
│          (API 配置管理 + 密钥存储)                           │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    API 适配层                                │
│          (统一 API 接口 + 多提供商适配)                       │
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ OpenAI       │  │ Anthropic    │  │ 自定义        │      │
│  │ Adapter      │  │ Adapter      │  │ Adapter       │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ Azure OpenAI │  │ Ollama       │  │ vLLM         │      │
│  │ Adapter      │  │ Adapter      │  │ Adapter       │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    调用管理层                                │
│          (负载均衡 + 限流 + 重试 + 监控)                      │
└─────────────────────────────────────────────────────────────┘
```

## 核心设计

### 1. API 配置模型

```python
from pydantic import BaseModel, Field, validator
from typing import Optional, Dict, Any, List
from enum import Enum


class APIProvider(str, Enum):
    """API 提供商"""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    AZURE_OPENAI = "azure_openai"
    OLLAMA = "ollama"
    VLLM = "vllm"
    CUSTOM = "custom"


class APIConfig(BaseModel):
    """API 配置"""
    id: str
    name: str
    provider: APIProvider
    api_key: Optional[str] = None  # 加密存储
    api_base: Optional[str] = None
    model: str
    parameters: Dict[str, Any] = Field(default_factory=dict)

    # 高级配置
    timeout: int = 60
    max_retries: int = 3
    retry_delay: float = 1.0

    # 速率限制
    rate_limit_rpm: Optional[int] = None  # 每分钟请求数
    rate_limit_tpm: Optional[int] = None  # 每分钟 token 数

    # 成本跟踪
    cost_per_1k_input: Optional[float] = None
    cost_per_1k_output: Optional[float] = None

    is_active: bool = True

    @validator('api_base')
    def validate_api_base(cls, v, values):
        """验证 API base URL"""
        if v and not v.startswith(('http://', 'https://')):
            raise ValueError('API base must be a valid URL')
        return v

    class Config:
        use_enum_values = True


class APIConfigCreate(BaseModel):
    """创建 API 配置"""
    name: str
    provider: APIProvider
    api_key: str
    api_base: Optional[str] = None
    model: str
    parameters: Optional[Dict[str, Any]] = None


class APIConfigUpdate(BaseModel):
    """更新 API 配置"""
    name: Optional[str] = None
    api_key: Optional[str] = None
    api_base: Optional[str] = None
    model: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None
```

### 2. 统一 LLM 接口

```python
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, AsyncIterator


class Message(BaseModel):
    """消息模型"""
    role: str  # system, user, assistant
    content: str
    name: Optional[str] = None


class ChatCompletionRequest(BaseModel):
    """聊天完成请求"""
    messages: List[Message]
    model: Optional[str] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    top_p: Optional[float] = None
    stream: bool = False
    tools: Optional[List[Dict[str, Any]]] = None
    tool_choice: Optional[str] = None


class ChatCompletionResponse(BaseModel):
    """聊天完成响应"""
    id: str
    model: str
    choices: List[Dict[str, Any]]
    usage: Dict[str, int]
    created: int


class LLMClient(ABC):
    """LLM 客户端基类"""

    def __init__(self, config: APIConfig):
        self.config = config

    @abstractmethod
    async def chat_completion(
        self,
        request: ChatCompletionRequest
    ) -> ChatCompletionResponse:
        """聊天完成"""
        pass

    @abstractmethod
    async def chat_completion_stream(
        self,
        request: ChatCompletionRequest
    ) -> AsyncIterator[str]:
        """流式聊天完成"""
        pass

    @abstractmethod
    async def embeddings(
        self,
        texts: List[str]
    ) -> List[List[float]]:
        """生成嵌入向量"""
        pass

    @abstractmethod
    async def test_connection(self) -> bool:
        """测试连接"""
        pass


class OpenAIClient(LLMClient):
    """OpenAI 客户端"""

    def __init__(self, config: APIConfig):
        super().__init__(config)
        from openai import AsyncOpenAI

        self.client = AsyncOpenAI(
            api_key=config.api_key,
            base_url=config.api_base or "https://api.openai.com/v1",
            timeout=config.timeout,
            max_retries=config.max_retries
        )

    async def chat_completion(
        self,
        request: ChatCompletionRequest
    ) -> ChatCompletionResponse:
        """聊天完成"""
        messages = [{"role": m.role, "content": m.content} for m in request.messages]

        params = {
            "model": request.model or self.config.model,
            "messages": messages,
            "temperature": request.temperature or self.config.parameters.get("temperature", 0.7),
            "max_tokens": request.max_tokens or self.config.parameters.get("max_tokens"),
        }

        if request.tools:
            params["tools"] = request.tools
            params["tool_choice"] = request.tool_choice or "auto"

        response = await self.client.chat.completions.create(**params)

        return ChatCompletionResponse(
            id=response.id,
            model=response.model,
            choices=[choice.dict() for choice in response.choices],
            usage={
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens
            },
            created=response.created
        )

    async def chat_completion_stream(
        self,
        request: ChatCompletionRequest
    ) -> AsyncIterator[str]:
        """流式聊天完成"""
        messages = [{"role": m.role, "content": m.content} for m in request.messages]

        stream = await self.client.chat.completions.create(
            model=request.model or self.config.model,
            messages=messages,
            temperature=request.temperature or self.config.parameters.get("temperature", 0.7),
            stream=True
        )

        async for chunk in stream:
            if chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    async def embeddings(
        self,
        texts: List[str]
    ) -> List[List[float]]:
        """生成嵌入向量"""
        response = await self.client.embeddings.create(
            model="text-embedding-3-small",
            input=texts
        )
        return [item.embedding for item in response.data]

    async def test_connection(self) -> bool:
        """测试连接"""
        try:
            await self.client.models.list()
            return True
        except Exception:
            return False


class AnthropicClient(LLMClient):
    """Anthropic Claude 客户端"""

    def __init__(self, config: APIConfig):
        super().__init__(config)
        from anthropic import AsyncAnthropic

        self.client = AsyncAnthropic(
            api_key=config.api_key,
            timeout=config.timeout,
            max_retries=config.max_retries
        )

    async def chat_completion(
        self,
        request: ChatCompletionRequest
    ) -> ChatCompletionResponse:
        """聊天完成"""
        # Claude API 格式略有不同
        system_message = None
        messages = []

        for m in request.messages:
            if m.role == "system":
                system_message = m.content
            else:
                messages.append({"role": m.role, "content": m.content})

        params = {
            "model": request.model or self.config.model,
            "messages": messages,
            "max_tokens": request.max_tokens or self.config.parameters.get("max_tokens", 4096),
        }

        if system_message:
            params["system"] = system_message

        if request.temperature:
            params["temperature"] = request.temperature

        response = await self.client.messages.create(**params)

        return ChatCompletionResponse(
            id=response.id,
            model=response.model,
            choices=[{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": response.content[0].text
                },
                "finish_reason": response.stop_reason
            }],
            usage={
                "prompt_tokens": response.usage.input_tokens,
                "completion_tokens": response.usage.output_tokens,
                "total_tokens": response.usage.input_tokens + response.usage.output_tokens
            },
            created=int(response.created)
        )

    async def chat_completion_stream(
        self,
        request: ChatCompletionRequest
    ) -> AsyncIterator[str]:
        """流式聊天完成"""
        system_message = None
        messages = []

        for m in request.messages:
            if m.role == "system":
                system_message = m.content
            else:
                messages.append({"role": m.role, "content": m.content})

        params = {
            "model": request.model or self.config.model,
            "messages": messages,
            "max_tokens": request.max_tokens or self.config.parameters.get("max_tokens", 4096),
        }

        if system_message:
            params["system"] = system_message

        async with self.client.messages.stream(**params) as stream:
            async for text in stream.text_stream:
                yield text

    async def embeddings(
        self,
        texts: List[str]
    ) -> List[List[float]]:
        """Anthropic 暂不支持 embedding"""
        raise NotImplementedError("Anthropic does not provide embedding API")

    async def test_connection(self) -> bool:
        """测试连接"""
        try:
            await self.client.messages.create(
                model=self.config.model,
                max_tokens=10,
                messages=[{"role": "user", "content": "test"}]
            )
            return True
        except Exception:
            return False


class OllamaClient(LLMClient):
    """Ollama 本地模型客户端"""

    def __init__(self, config: APIConfig):
        super().__init__(config)
        import httpx

        self.base_url = config.api_base or "http://localhost:11434"
        self.client = httpx.AsyncClient(timeout=config.timeout)

    async def chat_completion(
        self,
        request: ChatCompletionRequest
    ) -> ChatCompletionResponse:
        """聊天完成"""
        messages = [{"role": m.role, "content": m.content} for m in request.messages]

        response = await self.client.post(
            f"{self.base_url}/api/chat",
            json={
                "model": request.model or self.config.model,
                "messages": messages,
                "stream": False,
                "options": {
                    "temperature": request.temperature or self.config.parameters.get("temperature", 0.7),
                    "num_predict": request.max_tokens or self.config.parameters.get("max_tokens"),
                }
            }
        )

        data = response.json()

        return ChatCompletionResponse(
            id=data.get("created_at", ""),
            model=data["model"],
            choices=[{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": data["message"]["content"]
                },
                "finish_reason": "stop"
            }],
            usage={
                "prompt_tokens": data.get("prompt_eval_count", 0),
                "completion_tokens": data.get("eval_count", 0),
                "total_tokens": data.get("prompt_eval_count", 0) + data.get("eval_count", 0)
            },
            created=int(data.get("created_at", 0))
        )

    async def chat_completion_stream(
        self,
        request: ChatCompletionRequest
    ) -> AsyncIterator[str]:
        """流式聊天完成"""
        messages = [{"role": m.role, "content": m.content} for m in request.messages]

        async with self.client.stream(
            "POST",
            f"{self.base_url}/api/chat",
            json={
                "model": request.model or self.config.model,
                "messages": messages,
                "stream": True
            }
        ) as response:
            async for line in response.aiter_lines():
                if line:
                    import json
                    data = json.loads(line)
                    if "message" in data:
                        yield data["message"].get("content", "")

    async def embeddings(
        self,
        texts: List[str]
    ) -> List[List[float]]:
        """生成嵌入向量"""
        embeddings = []

        for text in texts:
            response = await self.client.post(
                f"{self.base_url}/api/embeddings",
                json={
                    "model": self.config.parameters.get("embedding_model", "nomic-embed-text"),
                    "prompt": text
                }
            )
            data = response.json()
            embeddings.append(data["embedding"])

        return embeddings

    async def test_connection(self) -> bool:
        """测试连接"""
        try:
            response = await self.client.get(f"{self.base_url}/api/tags")
            return response.status_code == 200
        except Exception:
            return False


class CustomAPIClient(LLMClient):
    """自定义 API 客户端（OpenAI 兼容格式）"""

    def __init__(self, config: APIConfig):
        super().__init__(config)
        import httpx

        self.base_url = config.api_base
        self.headers = {
            "Authorization": f"Bearer {config.api_key}",
            "Content-Type": "application/json"
        }
        self.client = httpx.AsyncClient(timeout=config.timeout)

    async def chat_completion(
        self,
        request: ChatCompletionRequest
    ) -> ChatCompletionResponse:
        """聊天完成（OpenAI 兼容格式）"""
        messages = [{"role": m.role, "content": m.content} for m in request.messages]

        response = await self.client.post(
            f"{self.base_url}/chat/completions",
            headers=self.headers,
            json={
                "model": request.model or self.config.model,
                "messages": messages,
                "temperature": request.temperature or self.config.parameters.get("temperature", 0.7),
                "max_tokens": request.max_tokens or self.config.parameters.get("max_tokens"),
                "stream": False
            }
        )

        data = response.json()

        return ChatCompletionResponse(
            id=data["id"],
            model=data["model"],
            choices=data["choices"],
            usage=data["usage"],
            created=data["created"]
        )

    async def chat_completion_stream(
        self,
        request: ChatCompletionRequest
    ) -> AsyncIterator[str]:
        """流式聊天完成"""
        messages = [{"role": m.role, "content": m.content} for m in request.messages]

        async with self.client.stream(
            "POST",
            f"{self.base_url}/chat/completions",
            headers=self.headers,
            json={
                "model": request.model or self.config.model,
                "messages": messages,
                "temperature": request.temperature,
                "stream": True
            }
        ) as response:
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data_str = line[6:]
                    if data_str.strip() == "[DONE]":
                        break
                    import json
                    data = json.loads(data_str)
                    if data["choices"][0].get("delta", {}).get("content"):
                        yield data["choices"][0]["delta"]["content"]

    async def embeddings(
        self,
        texts: List[str]
    ) -> List[List[float]]:
        """生成嵌入向量"""
        response = await self.client.post(
            f"{self.base_url}/embeddings",
            headers=self.headers,
            json={
                "model": self.config.parameters.get("embedding_model", "text-embedding-3-small"),
                "input": texts
            }
        )

        data = response.json()
        return [item["embedding"] for item in data["data"]]

    async def test_connection(self) -> bool:
        """测试连接"""
        try:
            response = await self.client.get(
                f"{self.base_url}/models",
                headers=self.headers
            )
            return response.status_code == 200
        except Exception:
            return False
```

### 3. API 配置管理服务

```python
from typing import List, Optional, Dict, Any
import hashlib
from cryptography.fernet import Fernet
import logging

logger = logging.getLogger(__name__)


class APICredentialManager:
    """API 凭证管理器"""

    def __init__(self, encryption_key: bytes):
        self.cipher = Fernet(encryption_key)

    def encrypt(self, plaintext: str) -> str:
        """加密"""
        return self.cipher.encrypt(plaintext.encode()).decode()

    def decrypt(self, ciphertext: str) -> str:
        """解密"""
        return self.cipher.decrypt(ciphertext.encode()).decode()


class APIConfigService:
    """API 配置服务"""

    def __init__(
        self,
        db_session,
        credential_manager: APICredentialManager
    ):
        self.db = db_session
        self.credential_manager = credential_manager

    async def create_config(
        self,
        user_id: str,
        config_create: APIConfigCreate
    ) -> APIConfig:
        """创建 API 配置"""
        import uuid

        # 加密 API Key
        encrypted_key = self.credential_manager.encrypt(config_create.api_key)

        config = APIConfig(
            id=str(uuid.uuid4()),
            name=config_create.name,
            provider=config_create.provider,
            api_key=encrypted_key,
            api_base=config_create.api_base,
            model=config_create.model,
            parameters=config_create.parameters or {}
        )

        # 存储到数据库
        await self.db.execute(
            """
            INSERT INTO api_configs
            (id, user_id, name, provider, api_key, api_base, model, parameters, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                config.id, user_id, config.name, config.provider,
                config.api_key, config.api_base, config.model,
                config.parameters, config.is_active
            )
        )

        await self.db.commit()

        logger.info(f"Created API config: {config.id} for user {user_id}")

        return config

    async def get_config(
        self,
        user_id: str,
        config_id: str
    ) -> Optional[APIConfig]:
        """获取 API 配置"""
        result = await self.db.execute(
            """
            SELECT id, name, provider, api_key, api_base, model, parameters, is_active
            FROM api_configs
            WHERE id = ? AND user_id = ?
            """,
            (config_id, user_id)
        )

        row = result.fetchone()
        if not row:
            return None

        return APIConfig(
            id=row[0],
            name=row[1],
            provider=row[2],
            api_key=row[3],  # 加密的
            api_base=row[4],
            model=row[5],
            parameters=row[6],
            is_active=row[7]
        )

    async def list_configs(
        self,
        user_id: str
    ) -> List[APIConfig]:
        """列出用户所有配置"""
        result = await self.db.execute(
            """
            SELECT id, name, provider, api_key, api_base, model, parameters, is_active
            FROM api_configs
            WHERE user_id = ?
            """,
            (user_id,)
        )

        configs = []
        for row in result.fetchall():
            configs.append(APIConfig(
                id=row[0],
                name=row[1],
                provider=row[2],
                api_key=row[3],
                api_base=row[4],
                model=row[5],
                parameters=row[6],
                is_active=row[7]
            ))

        return configs

    async def update_config(
        self,
        user_id: str,
        config_id: str,
        config_update: APIConfigUpdate
    ) -> Optional[APIConfig]:
        """更新 API 配置"""
        config = await self.get_config(user_id, config_id)
        if not config:
            return None

        # 更新字段
        update_data = config_update.dict(exclude_unset=True)

        if "api_key" in update_data:
            update_data["api_key"] = self.credential_manager.encrypt(update_data["api_key"])

        # 构建更新语句
        set_clause = ", ".join([f"{k} = ?" for k in update_data.keys()])
        values = list(update_data.values()) + [config_id, user_id]

        await self.db.execute(
            f"UPDATE api_configs SET {set_clause} WHERE id = ? AND user_id = ?",
            values
        )

        await self.db.commit()

        return await self.get_config(user_id, config_id)

    async def delete_config(
        self,
        user_id: str,
        config_id: str
    ) -> bool:
        """删除 API 配置"""
        result = await self.db.execute(
            "DELETE FROM api_configs WHERE id = ? AND user_id = ?",
            (config_id, user_id)
        )

        await self.db.commit()

        return result.rowcount > 0

    async def test_config(
        self,
        user_id: str,
        config_id: str
    ) -> Dict[str, Any]:
        """测试 API 配置"""
        config = await self.get_config(user_id, config_id)
        if not config:
            return {"success": False, "error": "Config not found"}

        # 解密 API Key
        decrypted_key = self.credential_manager.decrypt(config.api_key)
        config.api_key = decrypted_key

        # 创建客户端
        client = self._create_client(config)

        try:
            success = await client.test_connection()
            return {
                "success": success,
                "message": "Connection successful" if success else "Connection failed"
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }

    def _create_client(self, config: APIConfig) -> LLMClient:
        """创建 LLM 客户端"""
        clients = {
            APIProvider.OPENAI: OpenAIClient,
            APIProvider.ANTHROPIC: AnthropicClient,
            APIProvider.OLLAMA: OllamaClient,
            APIProvider.CUSTOM: CustomAPIClient,
        }

        client_class = clients.get(config.provider, CustomAPIClient)
        return client_class(config)
```

### 4. LLM 调用管理器

```python
from typing import Dict, Any, Optional
import asyncio
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


class RateLimiter:
    """速率限制器"""

    def __init__(
        self,
        rpm: Optional[int] = None,
        tpm: Optional[int] = None
    ):
        self.rpm = rpm
        self.tpm = tpm
        self.request_times: List[datetime] = []
        self.token_counts: List[tuple] = []

    async def acquire(self, tokens: int = 0):
        """获取令牌"""
        now = datetime.utcnow()

        # 清理过期记录
        cutoff = now - timedelta(minutes=1)
        self.request_times = [t for t in self.request_times if t > cutoff]
        self.token_counts = [(t, c) for t, c in self.token_counts if t > cutoff]

        # 检查请求限制
        if self.rpm and len(self.request_times) >= self.rpm:
            wait_time = (self.request_times[0] - cutoff).total_seconds()
            if wait_time > 0:
                await asyncio.sleep(wait_time)

        # 检查 token 限制
        if self.tpm:
            current_tpm = sum(c for _, c in self.token_counts)
            if current_tpm + tokens > self.tpm:
                # 等待最早的 token 过期
                wait_time = (self.token_counts[0][0] - cutoff).total_seconds()
                if wait_time > 0:
                    await asyncio.sleep(wait_time)

        # 记录
        self.request_times.append(now)
        if tokens > 0:
            self.token_counts.append((now, tokens))


class LLMCallManager:
    """LLM 调用管理器"""

    def __init__(self, config_service: APIConfigService):
        self.config_service = config_service
        self.clients: Dict[str, LLMClient] = {}
        self.rate_limiters: Dict[str, RateLimiter] = {}
        self.lock = asyncio.Lock()

    async def get_client(
        self,
        user_id: str,
        config_id: str
    ) -> LLMClient:
        """获取 LLM 客户端"""
        cache_key = f"{user_id}:{config_id}"

        async with self.lock:
            if cache_key not in self.clients:
                config = await self.config_service.get_config(user_id, config_id)
                if not config:
                    raise ValueError(f"Config not found: {config_id}")

                # 解密 API Key
                decrypted_key = self.config_service.credential_manager.decrypt(config.api_key)
                config.api_key = decrypted_key

                # 创建客户端
                client = self.config_service._create_client(config)
                self.clients[cache_key] = client

                # 创建速率限制器
                if config.rate_limit_rpm or config.rate_limit_tpm:
                    self.rate_limiters[cache_key] = RateLimiter(
                        rpm=config.rate_limit_rpm,
                        tpm=config.rate_limit_tpm
                    )

            return self.clients[cache_key]

    async def chat_completion(
        self,
        user_id: str,
        config_id: str,
        request: ChatCompletionRequest
    ) -> ChatCompletionResponse:
        """聊天完成"""
        client = await self.get_client(user_id, config_id)
        cache_key = f"{user_id}:{config_id}"

        # 速率限制
        if cache_key in self.rate_limiters:
            await self.rate_limiters[cache_key].acquire()

        # 重试逻辑
        max_retries = client.config.max_retries
        retry_delay = client.config.retry_delay

        for attempt in range(max_retries + 1):
            try:
                response = await client.chat_completion(request)

                # 记录使用情况
                await self._track_usage(user_id, config_id, response.usage)

                return response

            except Exception as e:
                if attempt == max_retries:
                    logger.error(f"LLM call failed after {max_retries} retries: {str(e)}")
                    raise

                logger.warning(f"LLM call failed (attempt {attempt + 1}), retrying: {str(e)}")
                await asyncio.sleep(retry_delay * (2 ** attempt))

    async def _track_usage(
        self,
        user_id: str,
        config_id: str,
        usage: Dict[str, int]
    ):
        """跟踪使用情况"""
        # 记录到数据库或监控系统
        logger.info(f"LLM usage - User: {user_id}, Config: {config_id}, Tokens: {usage}")

    async def clear_cache(self):
        """清空客户端缓存"""
        async with self.lock:
            self.clients.clear()
            self.rate_limiters.clear()
```

### 5. 成本跟踪

```python
from typing import Dict, List
from datetime import datetime, timedelta
from decimal import Decimal


class CostTracker:
    """成本跟踪器"""

    def __init__(self, db_session):
        self.db = db_session

    async def record_usage(
        self,
        user_id: str,
        config_id: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        cost_input: Decimal,
        cost_output: Decimal
    ):
        """记录使用情况"""
        total_cost = (input_tokens * cost_input + output_tokens * cost_output) / 1000

        await self.db.execute(
            """
            INSERT INTO llm_usage
            (user_id, config_id, model, input_tokens, output_tokens, cost, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, config_id, model, input_tokens, output_tokens, float(total_cost), datetime.utcnow())
        )

        await self.db.commit()

    async def get_usage_stats(
        self,
        user_id: str,
        period_days: int = 30
    ) -> Dict[str, Any]:
        """获取使用统计"""
        cutoff = datetime.utcnow() - timedelta(days=period_days)

        result = await self.db.execute(
            """
            SELECT
                config_id,
                model,
                SUM(input_tokens) as total_input_tokens,
                SUM(output_tokens) as total_output_tokens,
                SUM(cost) as total_cost,
                COUNT(*) as total_requests
            FROM llm_usage
            WHERE user_id = ? AND timestamp >= ?
            GROUP BY config_id, model
            """,
            (user_id, cutoff)
        )

        stats = {
            "period_days": period_days,
            "configs": [],
            "total_cost": Decimal("0"),
            "total_tokens": 0
        }

        for row in result.fetchall():
            config_stats = {
                "config_id": row[0],
                "model": row[1],
                "input_tokens": row[2],
                "output_tokens": row[3],
                "cost": row[4],
                "requests": row[5]
            }
            stats["configs"].append(config_stats)
            stats["total_cost"] += Decimal(str(row[4]))
            stats["total_tokens"] += row[2] + row[3]

        return stats

    async def get_daily_usage(
        self,
        user_id: str,
        days: int = 7
    ) -> List[Dict[str, Any]]:
        """获取每日使用情况"""
        cutoff = datetime.utcnow() - timedelta(days=days)

        result = await self.db.execute(
            """
            SELECT
                DATE(timestamp) as date,
                SUM(input_tokens + output_tokens) as tokens,
                SUM(cost) as cost,
                COUNT(*) as requests
            FROM llm_usage
            WHERE user_id = ? AND timestamp >= ?
            GROUP BY DATE(timestamp)
            ORDER BY date
            """,
            (user_id, cutoff)
        )

        daily_stats = []
        for row in result.fetchall():
            daily_stats.append({
                "date": row[0],
                "tokens": row[1],
                "cost": row[2],
                "requests": row[3]
            })

        return daily_stats
```

### 6. 预定义提供商配置

```python
# 预定义的提供商模板
PROVIDER_TEMPLATES = {
    APIProvider.OPENAI: {
        "name": "OpenAI",
        "api_base": "https://api.openai.com/v1",
        "models": [
            {"id": "gpt-4o", "name": "GPT-4o", "context_length": 128000},
            {"id": "gpt-4-turbo", "name": "GPT-4 Turbo", "context_length": 128000},
            {"id": "gpt-3.5-turbo", "name": "GPT-3.5 Turbo", "context_length": 16385},
        ],
        "default_parameters": {
            "temperature": 0.7,
            "max_tokens": 4096,
        },
        "rate_limits": {
            "rpm": 500,
            "tpm": 90000,
        },
        "pricing": {
            "gpt-4o": {"input": 0.005, "output": 0.015},
            "gpt-4-turbo": {"input": 0.01, "output": 0.03},
            "gpt-3.5-turbo": {"input": 0.0005, "output": 0.0015},
        }
    },

    APIProvider.ANTHROPIC: {
        "name": "Anthropic Claude",
        "api_base": "https://api.anthropic.com",
        "models": [
            {"id": "claude-3-5-sonnet-20241022", "name": "Claude 3.5 Sonnet", "context_length": 200000},
            {"id": "claude-3-opus-20240229", "name": "Claude 3 Opus", "context_length": 200000},
            {"id": "claude-3-haiku-20240307", "name": "Claude 3 Haiku", "context_length": 200000},
        ],
        "default_parameters": {
            "temperature": 0.7,
            "max_tokens": 4096,
        },
        "rate_limits": {
            "rpm": 60,
            "tpm": 40000,
        },
        "pricing": {
            "claude-3-5-sonnet-20241022": {"input": 0.003, "output": 0.015},
            "claude-3-opus-20240229": {"input": 0.015, "output": 0.075},
            "claude-3-haiku-20240307": {"input": 0.00025, "output": 0.00125},
        }
    },

    APIProvider.OLLAMA: {
        "name": "Ollama (Local)",
        "api_base": "http://localhost:11434",
        "models": [
            {"id": "llama3.1", "name": "Llama 3.1", "context_length": 128000},
            {"id": "qwen2.5", "name": "Qwen 2.5", "context_length": 32000},
            {"id": "mistral", "name": "Mistral", "context_length": 32000},
        ],
        "default_parameters": {
            "temperature": 0.7,
            "max_tokens": 4096,
        },
        "rate_limits": None,
        "pricing": None  # 本地模型免费
    },

    APIProvider.AZURE_OPENAI: {
        "name": "Azure OpenAI",
        "api_base": None,  # 用户自定义
        "models": [
            {"id": "gpt-4o", "name": "GPT-4o", "context_length": 128000},
            {"id": "gpt-35-turbo", "name": "GPT-3.5 Turbo", "context_length": 16385},
        ],
        "default_parameters": {
            "temperature": 0.7,
            "max_tokens": 4096,
        },
        "rate_limits": {
            "rpm": 500,
            "tpm": 90000,
        },
        "pricing": None  # Azure 定价不同
    },

    APIProvider.VLLM: {
        "name": "vLLM",
        "api_base": None,  # 用户自定义
        "models": [],  # 用户自定义
        "default_parameters": {
            "temperature": 0.7,
            "max_tokens": 4096,
        },
        "rate_limits": None,
        "pricing": None
    },

    APIProvider.CUSTOM: {
        "name": "Custom API",
        "api_base": None,
        "models": [],  # 用户自定义
        "default_parameters": {},
        "rate_limits": None,
        "pricing": None
    }
}


def get_provider_template(provider: APIProvider) -> Dict[str, Any]:
    """获取提供商模板"""
    return PROVIDER_TEMPLATES.get(provider, PROVIDER_TEMPLATES[APIProvider.CUSTOM])
```

## 数据库表结构

```sql
-- API 配置表
CREATE TABLE api_configs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    name VARCHAR(100) NOT NULL,
    provider VARCHAR(50) NOT NULL,
    api_key TEXT NOT NULL,  -- 加密存储
    api_base VARCHAR(255),
    model VARCHAR(100) NOT NULL,
    parameters JSONB DEFAULT '{}',
    timeout INTEGER DEFAULT 60,
    max_retries INTEGER DEFAULT 3,
    retry_delay FLOAT DEFAULT 1.0,
    rate_limit_rpm INTEGER,
    rate_limit_tpm INTEGER,
    cost_per_1k_input DECIMAL(10, 6),
    cost_per_1k_output DECIMAL(10, 6),
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, name)
);

-- LLM 使用记录表
CREATE TABLE llm_usage (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    config_id UUID NOT NULL REFERENCES api_configs(id),
    model VARCHAR(100) NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    cost DECIMAL(10, 6) NOT NULL,
    timestamp TIMESTAMP DEFAULT NOW()
);

-- 创建索引
CREATE INDEX idx_api_configs_user ON api_configs(user_id);
CREATE INDEX idx_llm_usage_user_timestamp ON llm_usage(user_id, timestamp);
CREATE INDEX idx_llm_usage_config ON llm_usage(config_id);
```

## API 端点设计

```python
from fastapi import APIRouter, Depends, HTTPException
from typing import List

router = APIRouter(prefix="/api/v1/llm-configs", tags=["LLM Configuration"])


@router.post("/", response_model=APIConfig)
async def create_config(
    config_create: APIConfigCreate,
    user_id: str = Depends(get_current_user_id),
    config_service: APIConfigService = Depends(get_config_service)
):
    """创建 API 配置"""
    return await config_service.create_config(user_id, config_create)


@router.get("/", response_model=List[APIConfig])
async def list_configs(
    user_id: str = Depends(get_current_user_id),
    config_service: APIConfigService = Depends(get_config_service)
):
    """列出用户所有 API 配置"""
    return await config_service.list_configs(user_id)


@router.get("/{config_id}", response_model=APIConfig)
async def get_config(
    config_id: str,
    user_id: str = Depends(get_current_user_id),
    config_service: APIConfigService = Depends(get_config_service)
):
    """获取单个 API 配置"""
    config = await config_service.get_config(user_id, config_id)
    if not config:
        raise HTTPException(status_code=404, detail="Config not found")
    return config


@router.patch("/{config_id}", response_model=APIConfig)
async def update_config(
    config_id: str,
    config_update: APIConfigUpdate,
    user_id: str = Depends(get_current_user_id),
    config_service: APIConfigService = Depends(get_config_service)
):
    """更新 API 配置"""
    config = await config_service.update_config(user_id, config_id, config_update)
    if not config:
        raise HTTPException(status_code=404, detail="Config not found")
    return config


@router.delete("/{config_id}")
async def delete_config(
    config_id: str,
    user_id: str = Depends(get_current_user_id),
    config_service: APIConfigService = Depends(get_config_service)
):
    """删除 API 配置"""
    success = await config_service.delete_config(user_id, config_id)
    if not success:
        raise HTTPException(status_code=404, detail="Config not found")
    return {"message": "Config deleted"}


@router.post("/{config_id}/test")
async def test_config(
    config_id: str,
    user_id: str = Depends(get_current_user_id),
    config_service: APIConfigService = Depends(get_config_service)
):
    """测试 API 配置连接"""
    result = await config_service.test_config(user_id, config_id)
    return result


@router.get("/{config_id}/usage")
async def get_usage_stats(
    config_id: str,
    days: int = 30,
    user_id: str = Depends(get_current_user_id),
    cost_tracker: CostTracker = Depends(get_cost_tracker)
):
    """获取使用统计"""
    return await cost_tracker.get_usage_stats(user_id, days)


@router.get("/providers/templates")
async def get_provider_templates():
    """获取提供商模板"""
    return PROVIDER_TEMPLATES
```

## 前端配置界面建议

```typescript
// Vue 3 组件示例
interface APIConfigForm {
  name: string;
  provider: APIProvider;
  apiKey: string;
  apiBase?: string;
  model: string;
  parameters: {
    temperature: number;
    maxTokens: number;
  };
}

// 配置向导
const steps = [
  {
    title: '选择提供商',
    component: 'ProviderSelector',
  },
  {
    title: '配置 API',
    component: 'APIConfigForm',
  },
  {
    title: '选择模型',
    component: 'ModelSelector',
  },
  {
    title: '高级设置',
    component: 'AdvancedSettings',
  },
  {
    title: '测试连接',
    component: 'ConnectionTest',
  },
];
```

## 安全最佳实践

1. **API Key 加密存储**
   - 使用强加密算法（AES-256 或 Fernet）
   - 密钥管理使用 Vault 或环境变量
   - API Key 不在前端显示（只显示末尾几位）

2. **访问控制**
   - 每个用户只能访问自己的配置
   - 敏感操作需要二次验证
   - 审计日志记录所有配置变更

3. **速率限制**
   - 防止 API Key 滥用
   - 用户级别和配置级别限制
   - 自动降级和告警

4. **成本控制**
   - 设置预算上限
   - 异常使用检测
   - 定期报告

## 下一步

- [工作流引擎设计](./workflow-engine.md) - 工作流编排
- [API 接口文档](./api-reference.md) - 完整 API 文档
