# 知识库 RAG 系统设计

## 概览

本文档设计 OpsMind 平台的知识库 RAG（Retrieval-Augmented Generation）系统，基于 Milvus 向量数据库实现运维知识的智能检索和增强。

## 架构设计

```
┌─────────────────────────────────────────────────────────────┐
│                    Agent 知识检索层                          │
│          (RAG Retriever + Context Builder)                  │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    向量检索层                                │
│          (Milvus + Embedding Model)                         │
│                                                              │
│  ┌──────────────────────────────────────────────────┐      │
│  │  Milvus Collections                               │      │
│  │  - network_config    (网络配置模板)               │      │
│  │  - troubleshooting    (故障案例)                  │      │
│  │  - best_practices     (最佳实践)                  │      │
│  │  - device_manuals     (设备手册)                  │      │
│  └──────────────────────────────────────────────────┘      │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    知识处理层                                │
│          (ETL Pipeline + Document Processor)                │
│                                                              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  │
│  │ PDF 解析  │  │ Word 解析 │  │ HTML 解析 │  │ 日志分析 │  │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘  │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    知识源层                                  │
│                                                              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  │
│  │ 设备手册  │  │ 配置模板  │  │ 故障案例  │  │ 操作规程  │  │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘  │
└─────────────────────────────────────────────────────────────┘
```

## 核心组件设计

### 1. 文档模型

```python
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum


class KnowledgeType(str, Enum):
    """知识类型"""
    DEVICE_MANUAL = "device_manual"          # 设备手册
    CONFIG_TEMPLATE = "config_template"       # 配置模板
    TROUBLESHOOTING = "troubleshooting"      # 故障案例
    BEST_PRACTICE = "best_practice"           # 最佳实践
    OPERATION_GUIDE = "operation_guide"       # 操作指南
    ERROR_CODE = "error_code"                 # 错误码参考
    API_DOC = "api_doc"                       # API 文档


class DocumentMetadata(BaseModel):
    """文档元数据"""
    source: str                               # 来源
    title: str                                # 标题
    author: Optional[str] = None              # 作者
    version: Optional[str] = None             # 版本
    created_at: datetime                      # 创建时间
    updated_at: datetime                      # 更新时间
    tags: List[str] = Field(default_factory=list)  # 标签
    device_type: Optional[str] = None        # 设备类型
    vendor: Optional[str] = None              # 厂商

    class Config:
        arbitrary_types_allowed = True


class Document(BaseModel):
    """文档模型"""
    id: str
    content: str
    metadata: DocumentMetadata
    knowledge_type: KnowledgeType
    embedding: Optional[List[float]] = None
    chunks: List["DocumentChunk"] = Field(default_factory=list)


class DocumentChunk(BaseModel):
    """文档块"""
    id: str
    document_id: str
    content: str
    embedding: Optional[List[float]] = None
    chunk_index: int
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RetrievalResult(BaseModel):
    """检索结果"""
    chunk: DocumentChunk
    document: Document
    score: float
    highlights: List[str] = Field(default_factory=list)


class RAGContext(BaseModel):
    """RAG 上下文"""
    query: str
    results: List[RetrievalResult]
    context_text: str
    sources: List[str]
    confidence: float
```

### 2. 文档处理 Pipeline

```python
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
import hashlib
import uuid


class DocumentProcessor(ABC):
    """文档处理器基类"""

    @abstractmethod
    async def process(self, file_path: str) -> Document:
        """处理文档"""
        pass

    @abstractmethod
    def supported_formats(self) -> List[str]:
        """支持的格式"""
        pass


class PDFProcessor(DocumentProcessor):
    """PDF 文档处理器"""

    async def process(self, file_path: str) -> Document:
        """处理 PDF 文档"""
        import pdfplumber

        with pdfplumber.open(file_path) as pdf:
            # 提取文本
            text_content = ""
            for page in pdf.pages:
                text_content += page.extract_text() + "\n"

            # 提取表格（如果有）
            tables = []
            for page in pdf.pages:
                tables.extend(page.extract_tables())

        # 生成文档 ID
        doc_id = self._generate_id(file_path)

        # 提取元数据
        metadata = await self._extract_metadata(file_path, pdf)

        return Document(
            id=doc_id,
            content=text_content,
            metadata=metadata,
            knowledge_type=KnowledgeType.DOCUMENT_MANUAL
        )

    def supported_formats(self) -> List[str]:
        return ["pdf"]

    def _generate_id(self, file_path: str) -> str:
        """生成文档 ID"""
        return hashlib.md5(file_path.encode()).hexdigest()

    async def _extract_metadata(self, file_path: str, pdf) -> DocumentMetadata:
        """提取元数据"""
        from pathlib import Path

        file_name = Path(file_path).stem

        # 尝试从 PDF 元数据提取
        pdf_metadata = pdf.metadata or {}

        return DocumentMetadata(
            source=file_path,
            title=pdf_metadata.get("Title", file_name),
            author=pdf_metadata.get("Author"),
            version=pdf_metadata.get("Version"),
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            tags=[],
        )


class MarkdownProcessor(DocumentProcessor):
    """Markdown 文档处理器"""

    async def process(self, file_path: str) -> Document:
        """处理 Markdown 文档"""
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        # 解析 frontmatter（如果有）
        metadata = self._parse_frontmatter(content, file_path)

        # 移除 frontmatter
        if content.startswith("---"):
            parts = content.split("---", 2)
            if len(parts) >= 3:
                content = parts[2].strip()

        doc_id = hashlib.md5(file_path.encode()).hexdigest()

        return Document(
            id=doc_id,
            content=content,
            metadata=metadata,
            knowledge_type=self._infer_knowledge_type(file_path, content)
        )

    def supported_formats(self) -> List[str]:
        return ["md", "markdown"]

    def _parse_frontmatter(self, content: str, file_path: str) -> DocumentMetadata:
        """解析 frontmatter"""
        import yaml

        metadata = DocumentMetadata(
            source=file_path,
            title=Path(file_path).stem,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )

        if content.startswith("---"):
            parts = content.split("---", 2)
            if len(parts) >= 2:
                try:
                    frontmatter = yaml.safe_load(parts[1])
                    if frontmatter:
                        metadata.title = frontmatter.get("title", metadata.title)
                        metadata.author = frontmatter.get("author")
                        metadata.tags = frontmatter.get("tags", [])
                except Exception:
                    pass

        return metadata

    def _infer_knowledge_type(self, file_path: str, content: str) -> KnowledgeType:
        """推断知识类型"""
        path_lower = file_path.lower()
        content_lower = content.lower()

        if "template" in path_lower or "配置模板" in content_lower:
            return KnowledgeType.CONFIG_TEMPLATE
        elif "troubleshoot" in path_lower or "故障" in content_lower:
            return KnowledgeType.TROUBLESHOOTING
        elif "best" in path_lower or "最佳实践" in content_lower:
            return KnowledgeType.BEST_PRACTICE
        else:
            return KnowledgeType.OPERATION_GUIDE


class LogBasedKnowledgeExtractor:
    """基于日志的知识提取器"""

    async def extract_from_incident(
        self,
        incident_log: str,
        resolution: str
    ) -> Document:
        """从故障事件提取知识"""

        # 使用 LLM 提取关键信息
        prompt = f"""
        从以下故障事件中提取关键知识点：

        故障日志：
        {incident_log}

        解决方案：
        {resolution}

        请提取：
        1. 故障现象描述
        2. 根本原因
        3. 解决步骤
        4. 预防措施

        以结构化格式输出。
        """

        # 这里应该调用 LLM
        extracted_content = await self._call_llm(prompt)

        return Document(
            id=str(uuid.uuid4()),
            content=extracted_content,
            metadata=DocumentMetadata(
                source="incident_log",
                title=f"故障案例 - {datetime.now().strftime('%Y%m%d')}",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
                tags=["auto-extracted", "incident"],
            ),
            knowledge_type=KnowledgeType.TROUBLESHOOTING
        )
```

### 3. 文档分块策略

```python
from typing import List
import re


class ChunkingStrategy(ABC):
    """分块策略基类"""

    @abstractmethod
    def chunk(self, document: Document) -> List[DocumentChunk]:
        """分块"""
        pass


class FixedSizeChunker(ChunkingStrategy):
    """固定大小分块"""

    def __init__(
        self,
        chunk_size: int = 1000,
        overlap: int = 200
    ):
        self.chunk_size = chunk_size
        self.overlap = overlap

    def chunk(self, document: Document) -> List[DocumentChunk]:
        """固定大小分块"""
        chunks = []
        content = document.content

        start = 0
        chunk_index = 0

        while start < len(content):
            end = start + self.chunk_size
            chunk_content = content[start:end]

            chunk = DocumentChunk(
                id=f"{document.id}_chunk_{chunk_index}",
                document_id=document.id,
                content=chunk_content,
                chunk_index=chunk_index,
                metadata={
                    "start": start,
                    "end": end,
                }
            )
            chunks.append(chunk)

            start = end - self.overlap
            chunk_index += 1

        return chunks


class SemanticChunker(ChunkingStrategy):
    """语义分块"""

    def __init__(self, max_chunk_size: int = 1500):
        self.max_chunk_size = max_chunk_size

    def chunk(self, document: Document) -> List[DocumentChunk]:
        """按语义段落分块"""
        content = document.content
        chunks = []

        # 按段落分割
        paragraphs = re.split(r'\n\s*\n', content)

        current_chunk = ""
        chunk_index = 0

        for para in paragraphs:
            if len(current_chunk) + len(para) > self.max_chunk_size:
                if current_chunk:
                    chunks.append(self._create_chunk(
                        document, current_chunk, chunk_index
                    ))
                    chunk_index += 1
                    current_chunk = para
            else:
                current_chunk += "\n\n" + para if current_chunk else para

        if current_chunk:
            chunks.append(self._create_chunk(document, current_chunk, chunk_index))

        return chunks

    def _create_chunk(
        self,
        document: Document,
        content: str,
        index: int
    ) -> DocumentChunk:
        """创建文档块"""
        return DocumentChunk(
            id=f"{document.id}_chunk_{index}",
            document_id=document.id,
            content=content.strip(),
            chunk_index=index,
            metadata={}
        )


class SlidingWindowChunker(ChunkingStrategy):
    """滑动窗口分块"""

    def __init__(
        self,
        window_size: int = 500,
        stride: int = 250
    ):
        self.window_size = window_size
        self.stride = stride

    def chunk(self, document: Document) -> List[DocumentChunk]:
        """滑动窗口分块"""
        chunks = []
        content = document.content

        start = 0
        chunk_index = 0

        while start < len(content):
            end = min(start + self.window_size, len(content))
            chunk_content = content[start:end]

            chunks.append(DocumentChunk(
                id=f"{document.id}_chunk_{chunk_index}",
                document_id=document.id,
                content=chunk_content,
                chunk_index=chunk_index,
                metadata={
                    "window_start": start,
                    "window_end": end,
                }
            ))

            start += self.stride
            chunk_index += 1

        return chunks


class HierarchicalChunker(ChunkingStrategy):
    """层次化分块（针对长文档）"""

    def __init__(self):
        self.chapter_chunker = SemanticChunker(max_chunk_size=3000)
        self.paragraph_chunker = SemanticChunker(max_chunk_size=500)

    def chunk(self, document: Document) -> List[DocumentChunk]:
        """层次化分块"""
        content = document.content

        # 1. 按章节分割
        chapters = self._split_chapters(content)

        chunks = []
        chunk_index = 0

        for chapter_title, chapter_content in chapters:
            # 2. 每章节按段落分割
            paragraphs = self._split_paragraphs(chapter_content)

            current_chunk = ""
            for para in paragraphs:
                if len(current_chunk) + len(para) > 500:
                    if current_chunk:
                        chunks.append(DocumentChunk(
                            id=f"{document.id}_chunk_{chunk_index}",
                            document_id=document.id,
                            content=f"{chapter_title}\n\n{current_chunk}",
                            chunk_index=chunk_index,
                            metadata={
                                "chapter": chapter_title,
                                "level": "paragraph"
                            }
                        ))
                        chunk_index += 1
                    current_chunk = para
                else:
                    current_chunk += "\n\n" + para if current_chunk else para

            if current_chunk:
                chunks.append(DocumentChunk(
                    id=f"{document.id}_chunk_{chunk_index}",
                    document_id=document.id,
                    content=f"{chapter_title}\n\n{current_chunk}",
                    chunk_index=chunk_index,
                    metadata={
                        "chapter": chapter_title,
                        "level": "paragraph"
                    }
                ))
                chunk_index += 1

        return chunks

    def _split_chapters(self, content: str) -> List[tuple]:
        """按章节分割"""
        # 匹配标题模式（# Title, ## Title 等）
        pattern = r'^(#{1,6}\s+.+)$'
        parts = re.split(pattern, content, flags=re.MULTILINE)

        chapters = []
        for i in range(1, len(parts), 2):
            if i + 1 < len(parts):
                chapters.append((parts[i], parts[i + 1]))

        return chapters if chapters else [("Main", content)]

    def _split_paragraphs(self, content: str) -> List[str]:
        """按段落分割"""
        return [p.strip() for p in content.split('\n\n') if p.strip()]
```

### 4. 向量嵌入

```python
from typing import List, Optional
from abc import ABC, abstractmethod
import numpy as np


class EmbeddingModel(ABC):
    """嵌入模型基类"""

    @abstractmethod
    async def embed(self, text: str) -> List[float]:
        """生成嵌入向量"""
        pass

    @abstractmethod
    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """批量生成嵌入向量"""
        pass

    @property
    @abstractmethod
    def dimension(self) -> int:
        """向量维度"""
        pass


class OpenAIEmbedding(EmbeddingModel):
    """OpenAI Embedding 模型"""

    def __init__(
        self,
        model: str = "text-embedding-3-small",
        api_key: Optional[str] = None
    ):
        self.model = model
        self.api_key = api_key
        self._dimension = 1536 if "small" in model else 3072

    async def embed(self, text: str) -> List[float]:
        """生成嵌入向量"""
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=self.api_key)

        response = await client.embeddings.create(
            model=self.model,
            input=text
        )

        return response.data[0].embedding

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """批量生成嵌入向量"""
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=self.api_key)

        # 分批处理（每批最多 2048 个）
        batch_size = 100
        all_embeddings = []

        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            response = await client.embeddings.create(
                model=self.model,
                input=batch
            )
            batch_embeddings = [item.embedding for item in response.data]
            all_embeddings.extend(batch_embeddings)

        return all_embeddings

    @property
    def dimension(self) -> int:
        return self._dimension


class LocalEmbedding(EmbeddingModel):
    """本地嵌入模型（sentence-transformers）"""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model_name)
        self._dimension = self.model.get_sentence_embedding_dimension()

    async def embed(self, text: str) -> List[float]:
        """生成嵌入向量"""
        embedding = self.model.encode(text)
        return embedding.tolist()

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """批量生成嵌入向量"""
        embeddings = self.model.encode(texts)
        return embeddings.tolist()

    @property
    def dimension(self) -> int:
        return self._dimension
```

### 5. Milvus 向量存储

```python
from pymilvus import connections, Collection, FieldSchema, CollectionSchema, DataType
from typing import List, Optional, Dict, Any
import uuid


class MilvusVectorStore:
    """Milvus 向量存储"""

    def __init__(
        self,
        host: str = "localhost",
        port: int = 19530,
        alias: str = "default"
    ):
        connections.connect(
            alias=alias,
            host=host,
            port=port
        )
        self.alias = alias
        self.embedding_model: Optional[EmbeddingModel] = None

    def set_embedding_model(self, model: EmbeddingModel):
        """设置嵌入模型"""
        self.embedding_model = model

    async def create_collection(
        self,
        collection_name: str,
        vector_size: Optional[int] = None,
        description: str = ""
    ):
        """创建集合"""
        if vector_size is None:
            vector_size = self.embedding_model.dimension if self.embedding_model else 1536

        # 定义字段
        fields = [
            FieldSchema(name="id", dtype=DataType.VARCHAR, is_primary=True, max_length=100),
            FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=vector_size),
            FieldSchema(name="document_id", dtype=DataType.VARCHAR, max_length=100),
            FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=65535),
            FieldSchema(name="chunk_index", dtype=DataType.INT64),
            FieldSchema(name="metadata", dtype=DataType.JSON),
        ]

        # 创建 schema
        schema = CollectionSchema(
            fields=fields,
            description=description,
            enable_dynamic_field=True
        )

        # 创建集合
        collection = Collection(
            name=collection_name,
            schema=schema,
            using=self.alias
        )

        # 创建索引（IVF_FLAT 索引）
        index_params = {
            "metric_type": "COSINE",
            "index_type": "IVF_FLAT",
            "params": {"nlist": 1024}
        }
        collection.create_index(
            field_name="embedding",
            index_params=index_params
        )

        # 加载集合
        collection.load()

    async def add_documents(
        self,
        collection_name: str,
        documents: List[Document]
    ):
        """添加文档"""
        if not self.embedding_model:
            raise ValueError("Embedding model not set")

        # 批量生成嵌入
        all_chunks = []
        for doc in documents:
            all_chunks.extend(doc.chunks)

        texts = [chunk.content for chunk in all_chunks]
        embeddings = await self.embedding_model.embed_batch(texts)

        # 准备插入数据
        data = [
            [chunk.id for chunk in all_chunks],           # id
            embeddings,                                    # embedding
            [chunk.document_id for chunk in all_chunks],  # document_id
            [chunk.content for chunk in all_chunks],      # content
            [chunk.chunk_index for chunk in all_chunks],  # chunk_index
            [chunk.metadata for chunk in all_chunks],     # metadata
        ]

        # 插入数据
        collection = Collection(collection_name, using=self.alias)
        collection.insert(data)

        # 刷新以确保数据持久化
        collection.flush()

    async def search(
        self,
        collection_name: str,
        query: str,
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[RetrievalResult]:
        """搜索"""
        if not self.embedding_model:
            raise ValueError("Embedding model not set")

        # 生成查询向量
        query_vector = await self.embedding_model.embed(query)

        # 加载集合
        collection = Collection(collection_name, using=self.alias)
        collection.load()

        # 构建搜索参数
        search_params = {
            "metric_type": "COSINE",
            "params": {"nprobe": 10}
        }

        # 构建过滤表达式
        filter_expr = None
        if filters:
            # Milvus 过滤表达式
            conditions = []
            for key, value in filters.items():
                if isinstance(value, str):
                    conditions.append(f'metadata["{key}"] == "{value}"')
                elif isinstance(value, (int, float)):
                    conditions.append(f'metadata["{key}"] == {value}')
                elif isinstance(value, bool):
                    conditions.append(f'metadata["{key}"] == {str(value).lower()}')
            filter_expr = " and ".join(conditions) if conditions else None

        # 执行搜索
        results = collection.search(
            data=[query_vector],
            anns_field="embedding",
            param=search_params,
            limit=top_k,
            expr=filter_expr,
            output_fields=["document_id", "content", "chunk_index", "metadata"]
        )

        # 构建结果
        retrieval_results = []
        for hits in results:
            for hit in hits:
                chunk = DocumentChunk(
                    id=hit.id,
                    document_id=hit.entity.get("document_id"),
                    content=hit.entity.get("content"),
                    chunk_index=hit.entity.get("chunk_index"),
                    metadata=hit.entity.get("metadata", {})
                )

                retrieval_results.append(RetrievalResult(
                    chunk=chunk,
                    document=None,
                    score=hit.distance,
                    highlights=[]
                ))

        return retrieval_results

    async def delete_document(
        self,
        collection_name: str,
        document_id: str
    ):
        """删除文档"""
        collection = Collection(collection_name, using=self.alias)

        # 删除表达式
        expr = f'document_id == "{document_id}"'

        # 删除数据
        collection.delete(expr)

        # 刷新
        collection.flush()

    async def update_document(
        self,
        collection_name: str,
        document: Document
    ):
        """更新文档"""
        # 先删除旧文档
        await self.delete_document(collection_name, document.id)

        # 添加新文档
        await self.add_documents(collection_name, [document])

    async def get_collection_stats(
        self,
        collection_name: str
    ) -> Dict[str, Any]:
        """获取集合统计信息"""
        collection = Collection(collection_name, using=self.alias)

        return {
            "name": collection_name,
            "num_entities": collection.num_entities,
            "description": collection.description,
        }

    async def drop_collection(
        self,
        collection_name: str
    ):
        """删除集合"""
        collection = Collection(collection_name, using=self.alias)
        collection.drop()
```

### 6. RAG 检索器

```python
from typing import List, Dict, Any, Optional
import asyncio


class HybridRetriever:
    """混合检索器（向量 + 关键词）"""

    def __init__(
        self,
        vector_store: MilvusVectorStore,
        keyword_index: Optional[Any] = None
    ):
        self.vector_store = vector_store
        self.keyword_index = keyword_index

    async def retrieve(
        self,
        query: str,
        collections: List[str],
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None,
        alpha: float = 0.7  # 向量检索权重
    ) -> List[RetrievalResult]:
        """混合检索"""

        # 并行执行向量检索和关键词检索
        vector_task = self._vector_search(query, collections, top_k * 2, filters)

        keyword_task = asyncio.create_task(
            self._keyword_search(query, top_k * 2) if self.keyword_index else asyncio.sleep(0)
        )

        vector_results = await vector_task
        keyword_results = await keyword_task if self.keyword_index else []

        # 融合结果
        if keyword_results:
            return self._fuse_results(vector_results, keyword_results, alpha)
        else:
            return vector_results[:top_k]

    async def _vector_search(
        self,
        query: str,
        collections: List[str],
        top_k: int,
        filters: Optional[Dict[str, Any]]
    ) -> List[RetrievalResult]:
        """向量搜索"""
        all_results = []

        for collection in collections:
            results = await self.vector_store.search(
                collection_name=collection,
                query=query,
                top_k=top_k,
                filters=filters
            )
            all_results.extend(results)

        # 按分数排序
        all_results.sort(key=lambda x: x.score, reverse=True)
        return all_results[:top_k]

    async def _keyword_search(
        self,
        query: str,
        top_k: int
    ) -> List[RetrievalResult]:
        """关键词搜索（BM25）"""
        # 实现 BM25 搜索
        pass

    def _fuse_results(
        self,
        vector_results: List[RetrievalResult],
        keyword_results: List[RetrievalResult],
        alpha: float
    ) -> List[RetrievalResult]:
        """融合结果（RRF 或加权）"""
        # Reciprocal Rank Fusion
        k = 60

        scores = {}
        results_map = {}

        for i, result in enumerate(vector_results):
            rank = i + 1
            score = alpha / (rank + k)
            chunk_id = result.chunk.id
            scores[chunk_id] = scores.get(chunk_id, 0) + score
            results_map[chunk_id] = result

        for i, result in enumerate(keyword_results):
            rank = i + 1
            score = (1 - alpha) / (rank + k)
            chunk_id = result.chunk.id
            scores[chunk_id] = scores.get(chunk_id, 0) + score
            if chunk_id not in results_map:
                results_map[chunk_id] = result

        # 排序
        sorted_ids = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)

        final_results = []
        for chunk_id in sorted_ids:
            result = results_map[chunk_id]
            result.score = scores[chunk_id]
            final_results.append(result)

        return final_results


class ContextBuilder:
    """上下文构建器"""

    def __init__(self, max_tokens: int = 3000):
        self.max_tokens = max_tokens

    async def build_context(
        self,
        query: str,
        results: List[RetrievalResult]
    ) -> RAGContext:
        """构建 RAG 上下文"""

        # 按相关性排序
        sorted_results = sorted(results, key=lambda x: x.score, reverse=True)

        # 构建上下文文本
        context_parts = []
        sources = []
        current_tokens = 0

        for result in sorted_results:
            chunk_text = result.chunk.content

            # 估算 token 数（简单估算：字符数 / 4）
            estimated_tokens = len(chunk_text) // 4

            if current_tokens + estimated_tokens > self.max_tokens:
                break

            context_parts.append(f"[来源: {result.chunk.document_id}]\n{chunk_text}")
            sources.append(result.chunk.document_id)
            current_tokens += estimated_tokens

        context_text = "\n\n---\n\n".join(context_parts)

        # 计算置信度
        confidence = self._calculate_confidence(sorted_results[:len(context_parts)])

        return RAGContext(
            query=query,
            results=sorted_results[:len(context_parts)],
            context_text=context_text,
            sources=list(set(sources)),
            confidence=confidence
        )

    def _calculate_confidence(self, results: List[RetrievalResult]) -> float:
        """计算置信度"""
        if not results:
            return 0.0

        # 基于分数和数量的置信度
        avg_score = sum(r.score for r in results) / len(results)
        count_factor = min(len(results) / 5, 1.0)

        return avg_score * count_factor
```

### 7. 知识管理服务

```python
from typing import List, Dict, Any, Optional
from pathlib import Path
import asyncio
import logging

logger = logging.getLogger(__name__)


class KnowledgeService:
    """知识管理服务"""

    def __init__(
        self,
        vector_store: QdrantVectorStore,
        embedding_model: EmbeddingModel
    ):
        self.vector_store = vector_store
        self.embedding_model = embedding_model
        self.processors: Dict[str, DocumentProcessor] = {}
        self.chunker = SemanticChunker()

        self.vector_store.set_embedding_model(embedding_model)

    def register_processor(self, processor: DocumentProcessor):
        """注册处理器"""
        for fmt in processor.supported_formats():
            self.processors[fmt] = processor

    async def ingest_document(
        self,
        file_path: str,
        collection: str,
        knowledge_type: Optional[KnowledgeType] = None
    ) -> Document:
        """导入文档"""

        # 选择处理器
        ext = Path(file_path).suffix.lstrip('.')
        processor = self.processors.get(ext)

        if not processor:
            raise ValueError(f"Unsupported file format: {ext}")

        # 处理文档
        document = await processor.process(file_path)

        if knowledge_type:
            document.knowledge_type = knowledge_type

        # 分块
        document.chunks = self.chunker.chunk(document)

        # 存储到向量数据库
        await self.vector_store.add_documents(collection, [document])

        logger.info(f"Ingested document: {file_path} -> {collection}")

        return document

    async def ingest_directory(
        self,
        dir_path: str,
        collection: str,
        knowledge_type: Optional[KnowledgeType] = None
    ) -> List[Document]:
        """导入目录"""
        directory = Path(dir_path)
        documents = []

        tasks = []
        for file_path in directory.rglob("*"):
            if file_path.is_file():
                ext = file_path.suffix.lstrip('.')
                if ext in self.processors:
                    tasks.append(
                        self.ingest_document(
                            str(file_path),
                            collection,
                            knowledge_type
                        )
                    )

        # 并行导入
        documents = await asyncio.gather(*tasks, return_exceptions=True)

        successful = [d for d in documents if not isinstance(d, Exception)]
        failed = [d for d in documents if isinstance(d, Exception)]

        logger.info(f"Ingested {len(successful)} documents, {len(failed)} failed")

        return successful

    async def search_knowledge(
        self,
        query: str,
        collections: List[str],
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None
    ) -> RAGContext:
        """搜索知识"""
        retriever = HybridRetriever(self.vector_store)

        results = await retriever.retrieve(
            query=query,
            collections=collections,
            top_k=top_k,
            filters=filters
        )

        context_builder = ContextBuilder()
        context = await context_builder.build_context(query, results)

        return context

    async def update_knowledge(
        self,
        collection: str,
        document_id: str,
        updates: Dict[str, Any]
    ):
        """更新知识"""
        # 实现更新逻辑
        pass

    async def delete_knowledge(
        self,
        collection: str,
        document_id: str
    ):
        """删除知识"""
        await self.vector_store.delete_document(collection, document_id)
```

## 知识库初始化

### 1. 预定义知识集合

```python
# 集合定义
COLLECTIONS = {
    "network_config": {
        "description": "网络设备配置模板",
        "knowledge_type": KnowledgeType.CONFIG_TEMPLATE,
        "tags": ["network", "configuration", "template"]
    },
    "troubleshooting": {
        "description": "故障案例和解决方案",
        "knowledge_type": KnowledgeType.TROUBLESHOOTING,
        "tags": ["troubleshooting", "incident", "solution"]
    },
    "best_practices": {
        "description": "最佳实践和操作指南",
        "knowledge_type": KnowledgeType.BEST_PRACTICE,
        "tags": ["best-practice", "guide", "optimization"]
    },
    "device_manuals": {
        "description": "设备手册和参考文档",
        "knowledge_type": KnowledgeType.DEVICE_MANUAL,
        "tags": ["manual", "reference", "documentation"]
    }
}


async def initialize_knowledge_base():
    """初始化知识库"""

    vector_store = MilvusVectorStore()
    embedding_model = OpenAIEmbedding()

    # 创建集合
    for collection_name, config in COLLECTIONS.items():
        await vector_store.create_collection(
            collection_name=collection_name,
            description=config["description"]
        )

    return KnowledgeService(vector_store, embedding_model)
```

### 2. 示例知识导入

```python
# 示例：导入 Cisco 配置模板
async def import_cisco_templates():
    service = await initialize_knowledge_base()

    # 注册处理器
    service.register_processor(MarkdownProcessor())
    service.register_processor(PDFProcessor())

    # 导入模板
    await service.ingest_directory(
        dir_path="./knowledge/network/cisco",
        collection="network_config",
        knowledge_type=KnowledgeType.CONFIG_TEMPLATE
    )


# 示例：导入故障案例
async def import_troubleshooting_cases():
    service = await initialize_knowledge_base()

    cases = [
        {
            "title": "交换机端口 Err-disabled 故障",
            "content": """
## 故障现象
交换机端口状态显示 err-disabled，无法转发流量。

## 根本原因
端口安全违规、BPDU 保护、链路翻动等。

## 解决步骤
1. 查看端口状态：`show interface status`
2. 查看错误原因：`show interface <interface> status err-disabled`
3. 修复根因
4. 恢复端口：`no shutdown`

## 预防措施
- 配置端口自动恢复
- 合理设置端口安全参数
            """,
            "tags": ["cisco", "err-disabled", "port-security"]
        }
    ]

    # 添加到知识库
    for case in cases:
        doc = Document(
            id=str(uuid.uuid4()),
            content=case["content"],
            metadata=DocumentMetadata(
                source="manual",
                title=case["title"],
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
                tags=case["tags"]
            ),
            knowledge_type=KnowledgeType.TROUBLESHOOTING
        )

        await service.vector_store.add_documents("troubleshooting", [doc])
```

## 性能优化

### 1. 缓存策略

```python
from functools import lru_cache
import hashlib


class CachedRetriever:
    """带缓存的检索器"""

    def __init__(self, retriever: HybridRetriever):
        self.retriever = retriever
        self.cache = {}

    @lru_cache(maxsize=1000)
    async def retrieve_cached(
        self,
        query: str,
        collections: tuple,
        top_k: int = 5
    ) -> List[RetrievalResult]:
        """缓存检索结果"""
        cache_key = self._make_cache_key(query, collections, top_k)

        if cache_key in self.cache:
            return self.cache[cache_key]

        results = await self.retriever.retrieve(
            query=query,
            collections=list(collections),
            top_k=top_k
        )

        self.cache[cache_key] = results
        return results

    def _make_cache_key(
        self,
        query: str,
        collections: tuple,
        top_k: int
    ) -> str:
        """生成缓存键"""
        key_str = f"{query}:{':'.join(collections)}:{top_k}"
        return hashlib.md5(key_str.encode()).hexdigest()
```

### 2. 批量处理

```python
class BatchProcessor:
    """批量处理器"""

    async def batch_embed_and_store(
        self,
        documents: List[Document],
        batch_size: int = 100
    ):
        """批量嵌入并存储"""

        for i in range(0, len(documents), batch_size):
            batch = documents[i:i + batch_size]

            # 批量分块
            all_chunks = []
            for doc in batch:
                doc.chunks = self.chunker.chunk(doc)
                all_chunks.extend(doc.chunks)

            # 批量嵌入
            texts = [chunk.content for chunk in all_chunks]
            embeddings = await self.embedding_model.embed_batch(texts)

            # 批量存储
            await self.vector_store.add_documents(collection_name, batch)
```

## 监控指标

```python
from prometheus_client import Counter, Histogram, Gauge

# 检索请求计数
RETRIEVAL_REQUESTS = Counter(
    'rag_retrieval_requests_total',
    'RAG 检索请求总数',
    ['collection', 'status']
)

# 检索延迟
RETRIEVAL_LATENCY = Histogram(
    'rag_retrieval_latency_seconds',
    'RAG 检索延迟',
    ['collection'],
    buckets=[0.1, 0.5, 1, 2, 5]
)

# 知识库大小
KNOWLEDGE_SIZE = Gauge(
    'rag_knowledge_size',
    '知识库文档数量',
    ['collection']
)

# 嵌入生成计数
EMBEDDING_COUNT = Counter(
    'rag_embedding_total',
    '嵌入生成次数',
    ['model']
)
```

## 下一步

- [工作流引擎设计](./workflow-engine.md) - 工作流编排
- [用户自定义 API 配置](./user-api-config.md) - 用户 API 配置方案
