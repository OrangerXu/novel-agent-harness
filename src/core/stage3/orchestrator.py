"""
Stage 3: 角色工厂 - 并发编排器
负责任务调度、并发控制、速率限制、异常处理
"""
import asyncio
from typing import List, Callable, Any, Dict
from dataclasses import dataclass
from datetime import datetime


@dataclass
class GenerationTask:
    character_id: str
    status: str = "pending"  # pending / running / completed / failed
    result: Any = None
    error: str = ""
    start_time: datetime = None
    end_time: datetime = None


class Orchestrator:
    """并发编排器"""

    def __init__(self, max_concurrent: int = 10, token_rate_limit: int = 100000):
        self.semaphore = asyncio.Semaphore(max_concurrent)
        self.token_rate_limit = token_rate_limit
        self.tasks: Dict[str, GenerationTask] = {}
        self.token_bucket = token_rate_limit  # 简化的令牌桶

    async def schedule(self, character_ids: List[str], generate_func: Callable) -> List[GenerationTask]:
        """调度多个角色的生成任务"""
        # 创建任务
        for char_id in character_ids:
            self.tasks[char_id] = GenerationTask(character_id=char_id)

        # 并发执行
        coroutines = [
            self._execute_with_semaphore(char_id, generate_func)
            for char_id in character_ids
        ]

        await asyncio.gather(*coroutines, return_exceptions=True)

        return list(self.tasks.values())

    async def _execute_with_semaphore(self, character_id: str, generate_func: Callable):
        """在信号量控制下执行任务"""
        async with self.semaphore:
            task = self.tasks[character_id]
            task.status = "running"
            task.start_time = datetime.now()

            try:
                result = await generate_func(character_id)
                task.result = result
                task.status = "completed"
            except Exception as e:
                task.error = str(e)
                task.status = "failed"
                print(f"角色 {character_id} 生成失败: {e}")

            task.end_time = datetime.now()

    def get_progress(self) -> Dict[str, Any]:
        """获取当前进度"""
        total = len(self.tasks)
        completed = sum(1 for t in self.tasks.values() if t.status == "completed")
        failed = sum(1 for t in self.tasks.values() if t.status == "failed")
        running = sum(1 for t in self.tasks.values() if t.status == "running")

        return {
            "total": total,
            "completed": completed,
            "failed": failed,
            "running": running,
            "progress_percent": (completed + failed) / total * 100 if total > 0 else 0,
        }
