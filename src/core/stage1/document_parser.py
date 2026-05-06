import os
import re
from typing import List
from pathlib import Path


class TextChunk:
    def __init__(self, content: str, chunk_type: str = "narrative", metadata: dict = None):
        self.content = content
        self.chunk_type = chunk_type  # narrative / dialogue / chapter_header
        self.metadata = metadata or {}


class DocumentParser:
    """多格式文档解析器"""

    CHAPTER_PATTERNS = [
        r"第[一二三四五六七八九十百千零\d]+章",  # 中文章节
        r"Chapter\s+\d+",  # 英文章节
        r"^#{1,2}\s+",  # Markdown H1/H2
    ]

    TIME_MARKERS = [
        r"[一二三四五六七八九十百千零\d]+年[后前]",
        r"[数几]日[后前]",
        r"[数几]月[后前]",
        r"翌日",
        r"次日",
        r"不久[后]",
    ]

    DIALOGUE_PATTERNS = [
        r'["""](.+?)["""]',  # 中文引号
        r'"(.+?)"',  # 英文引号
    ]

    def __init__(self, chunk_size: int = 1500, chunk_overlap: int = 300):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    async def parse(self, file_path: str, file_type: str = "auto") -> str:
        """解析文档为纯文本"""
        path = Path(file_path)

        if file_type == "auto":
            file_type = path.suffix.lower()

        if file_type in [".txt", ".md", ".markdown"]:
            return await self._parse_text(path)
        elif file_type == ".docx":
            return await self._parse_docx(path)
        elif file_type == ".pdf":
            return await self._parse_pdf(path)
        else:
            raise ValueError(f"不支持的文件类型: {file_type}")

    async def _parse_text(self, path: Path) -> str:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()

    async def _parse_docx(self, path: Path) -> str:
        try:
            from docx import Document
            doc = Document(path)
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            return "\n\n".join(paragraphs)
        except ImportError:
            raise ImportError("请安装 python-docx: pip install python-docx")

    async def _parse_pdf(self, path: Path) -> str:
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(path)
            text = ""
            for page in doc:
                text += page.get_text()
            doc.close()
            return text
        except ImportError:
            raise ImportError("请安装 PyMuPDF: pip install PyMuPDF")

    def chunk(self, text: str) -> List[TextChunk]:
        """语义分块策略"""
        chunks = []

        # 1. 按章节/场景边界切分
        sections = self._split_by_chapters(text)

        for section in sections:
            # 2. 检测对话-叙述交替
            sub_chunks = self._split_dialogue_narrative(section)

            for sub in sub_chunks:
                # 3. 时间跳跃检测
                time_splits = self._split_by_time_markers(sub)

                for piece in time_splits:
                    # 4. 如果仍过长，用滑动窗口兜底
                    if len(piece.content) > self.chunk_size * 2:
                        window_chunks = self._sliding_window_split(piece.content)
                        chunks.extend(window_chunks)
                    else:
                        chunks.append(piece)

        return chunks

    def _split_by_chapters(self, text: str) -> List[TextChunk]:
        """按章节边界切分"""
        pattern = "|".join(self.CHAPTER_PATTERNS)
        matches = list(re.finditer(pattern, text, re.MULTILINE))

        if not matches:
            return [TextChunk(text, "narrative")]

        sections = []
        for i, match in enumerate(matches):
            start = match.start()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            content = text[start:end].strip()
            sections.append(TextChunk(content, "chapter", {"header": match.group()}))

        return sections

    def _split_dialogue_narrative(self, chunk: TextChunk) -> List[TextChunk]:
        """按对话-叙述交替切分"""
        text = chunk.content
        pattern = r'(["""](.+?)["""])'
        parts = re.split(pattern, text)

        result = []
        for part in parts:
            if not part.strip():
                continue
            is_dialogue = part.startswith('"') or part.startswith('"')
            chunk_type = "dialogue" if is_dialogue else "narrative"
            result.append(TextChunk(part.strip(), chunk_type))

        return result if result else [chunk]

    def _split_by_time_markers(self, chunk: TextChunk) -> List[TextChunk]:
        """按时间标记切分"""
        text = chunk.content
        pattern = "|".join(self.TIME_MARKERS)
        matches = list(re.finditer(pattern, text))

        if len(matches) <= 1:
            return [chunk]

        result = []
        for i, match in enumerate(matches):
            start = match.start()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            content = text[start:end].strip()
            result.append(TextChunk(content, chunk.chunk_type, {"time_marker": match.group()}))

        return result

    def _sliding_window_split(self, text: str) -> List[TextChunk]:
        """滑动窗口兜底切分"""
        chunks = []
        start = 0

        while start < len(text):
            end = start + self.chunk_size
            if end >= len(text):
                chunks.append(TextChunk(text[start:], "narrative"))
                break

            # 尽量在句子边界切分
            chunk_text = text[start:end]
            last_period = max(chunk_text.rfind("。"), chunk_text.rfind("."), chunk_text.rfind("\n"))
            if last_period > self.chunk_size * 0.5:
                end = start + last_period + 1

            chunks.append(TextChunk(text[start:end], "narrative"))
            start = end - self.chunk_overlap

        return chunks
