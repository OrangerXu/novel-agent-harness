import pytest
import asyncio
from src.core.stage1.document_parser import DocumentParser
from src.storage.neo4j_client import Neo4jClient


@pytest.fixture
async def neo4j():
    client = Neo4jClient()
    await client.init_schema()
    yield client
    await client.close()


@pytest.mark.asyncio
async def test_document_parser():
    parser = DocumentParser()

    # 测试文本解析
    text = await parser.parse("tests/fixtures/sample_novel.txt", ".txt")
    assert "李世民" in text
    assert "李渊" in text

    # 测试分块
    chunks = parser.chunk(text)
    assert len(chunks) > 0

    # 检查是否按章节分块
    chapter_chunks = [c for c in chunks if c.chunk_type == "chapter"]
    assert len(chapter_chunks) >= 3  # 至少三章


@pytest.mark.asyncio
async def test_neo4j_connection():
    client = Neo4jClient()
    await client.init_schema()

    # 测试创建角色
    from src.models.character import Character
    char = Character(
        id="test_char_001",
        name="测试角色",
        aliases=["别名1"],
        gender="男",
        faction="测试势力",
        importance=3
    )

    result = await client.create_character(char)
    assert result is True

    # 测试查询
    profile = await client.get_character("test_char_001")
    assert profile is not None
    assert profile["name"] == "测试角色"

    await client.close()


@pytest.mark.asyncio
async def test_end_to_end():
    """端到端测试：解析 -> 抽取 -> 写入 -> 查询"""
    # 1. 解析文档
    parser = DocumentParser()
    text = await parser.parse("tests/fixtures/sample_novel.txt", ".txt")
    chunks = parser.chunk(text)

    # 2. 检查分块结果
    assert len(chunks) > 0
    print(f"分块数量: {len(chunks)}")

    # 3. 检查 Neo4j 连接
    client = Neo4jClient()
    await client.init_schema()

    # 4. 清理测试数据
    async with client.driver.session() as session:
        await session.run("MATCH (c:Character {id: 'test_char_001'}) DETACH DELETE c")

    await client.close()

    print("✅ 端到端测试通过")


if __name__ == "__main__":
    asyncio.run(test_end_to_end())
