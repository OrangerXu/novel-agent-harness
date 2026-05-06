import pytest
import asyncio
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.stage1.document_parser import DocumentParser
from src.storage.mock_neo4j import MockNeo4jClient
from src.models.character import Character, Relationship, Event


@pytest.mark.asyncio
async def test_document_parser():
    parser = DocumentParser()

    # 测试文本解析
    text = await parser.parse("tests/fixtures/sample_novel.txt", ".txt")
    assert "李世民" in text
    assert "李渊" in text
    print(f"✅ 文本解析成功，长度: {len(text)}")

    # 测试分块
    chunks = parser.chunk(text)
    assert len(chunks) > 0
    print(f"✅ 分块成功，共 {len(chunks)} 块")

    # 检查章节分块
    chapter_chunks = [c for c in chunks if c.chunk_type == "chapter"]
    print(f"✅ 章节块数量: {len(chapter_chunks)}")
    for c in chapter_chunks:
        print(f"   - {c.metadata.get('header', '无标题')}: {len(c.content)} 字符")


@pytest.mark.asyncio
async def test_mock_neo4j_crud():
    client = MockNeo4jClient()
    await client.init_schema()

    # 创建角色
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
    print("✅ 角色创建成功")

    # 查询角色
    profile = await client.get_character("test_char_001")
    assert profile is not None
    assert profile["name"] == "测试角色"
    print(f"✅ 角色查询成功: {profile['name']}")

    # 创建关系
    char2 = Character(
        id="test_char_002",
        name="测试角色2",
        importance=3
    )
    await client.create_character(char2)

    rel = Relationship(
        source_id="test_char_001",
        target_id="test_char_002",
        type="兄弟",
        strength=4
    )
    await client.create_relationship(rel)
    print("✅ 关系创建成功")

    # 创建事件
    event = Event(
        id="test_evt_001",
        description="测试事件",
        importance=5
    )
    await client.create_event(event)
    print("✅ 事件创建成功")

    # 查询带关系
    profile = await client.get_character("test_char_001")
    assert len(profile["relations"]) > 0
    print(f"✅ 关系查询成功: {len(profile['relations'])} 条关系")

    # 列出所有角色
    all_chars = await client.get_all_characters()
    assert len(all_chars) == 2
    print(f"✅ 角色列表查询成功: {len(all_chars)} 个角色")


@pytest.mark.asyncio
async def test_end_to_end_mock():
    """端到端测试：解析 -> 写入 Mock DB -> 查询"""
    print("\n🚀 开始端到端测试...")

    # 1. 解析文档
    parser = DocumentParser()
    text = await parser.parse("tests/fixtures/sample_novel.txt", ".txt")
    chunks = parser.chunk(text)
    print(f"✅ 文档解析完成，共 {len(chunks)} 块")

    # 2. 初始化 Mock DB
    client = MockNeo4jClient()
    await client.init_schema()

    # 3. 手动创建示例角色（模拟 LLM 抽取结果）
    characters = [
        Character(id="char_001", name="李世民", aliases=["秦王", "二郎"], gender="男", faction="唐", importance=5),
        Character(id="char_002", name="李渊", aliases=["唐高祖"], gender="男", faction="唐", importance=4),
        Character(id="char_003", name="李建成", aliases=["太子"], gender="男", faction="唐", importance=4),
        Character(id="char_004", name="魏征", aliases=["魏玄成"], gender="男", faction="唐", importance=4),
    ]

    for char in characters:
        await client.create_character(char)
    print(f"✅ 写入 {len(characters)} 个角色")

    # 4. 创建关系
    relationships = [
        Relationship(source_id="char_001", target_id="char_002", type="父子", strength=5),
        Relationship(source_id="char_001", target_id="char_003", type="兄弟", strength=2),
        Relationship(source_id="char_001", target_id="char_004", type="君臣", strength=5),
        Relationship(source_id="char_002", target_id="char_003", type="父子", strength=5),
    ]

    for rel in relationships:
        await client.create_relationship(rel)
    print(f"✅ 写入 {len(relationships)} 条关系")

    # 5. 查询验证
    profile = await client.get_character("char_001")
    assert profile["name"] == "李世民"
    assert len(profile["relations"]) == 3
    print(f"✅ 李世民查询成功，关系数: {len(profile['relations'])}")

    # 6. 列出所有角色
    all_chars = await client.get_all_characters()
    assert len(all_chars) == 4
    print(f"✅ 角色列表: {[c['name'] for c in all_chars]}")

    print("\n🎉 端到端测试全部通过！")


if __name__ == "__main__":
    asyncio.run(test_end_to_end_mock())
