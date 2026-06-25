"""视频片段数据模型"""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import uuid4


@dataclass
class VideoSegment:
    """视频片段"""
    start_ms: int          # 起始时间（毫秒）
    end_ms: int            # 结束时间（毫秒）
    name: str = ""         # 片段名称
    tags: list[str] = field(default_factory=list)   # 标签列表
    color: str = "#FFFFFF" # 标签颜色（用于进度条标记）
    created_at: str = ""   # 创建时间
    id: str = field(default_factory=lambda: uuid4().hex)  # 唯一标识
    
    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now().isoformat()
    
    @property
    def duration_ms(self) -> int:
        """片段时长（毫秒）"""
        return max(0, self.end_ms - self.start_ms)
    
    def contains(self, position_ms: int) -> bool:
        """检查位置是否在片段内（半开区间 start <= pos < end，避免相邻片段共享端点）"""
        return self.start_ms <= position_ms < self.end_ms
    
    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "start_ms": self.start_ms,
            "end_ms": self.end_ms,
            "name": self.name,
            "tags": self.tags,
            "color": self.color,
            "created_at": self.created_at,
            "id": self.id,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> 'VideoSegment':
        """从字典创建
        
        旧数据无 id 字段时自动生成，保证兼容。
        对 start/end 做基本校验，负数或 start>end 时归一化。
        """
        start_ms = int(data.get("start_ms", 0))
        end_ms = int(data.get("end_ms", 0))
        # 校验并归一化
        start_ms = max(0, start_ms)
        if end_ms < start_ms:
            end_ms = start_ms
        tags = data.get("tags", [])
        if not isinstance(tags, list):
            tags = []
        return cls(
            start_ms=start_ms,
            end_ms=end_ms,
            name=data.get("name", ""),
            tags=tags,
            color=data.get("color", "#FFFFFF"),
            created_at=data.get("created_at", ""),
            id=data.get("id") or uuid4().hex,
        )


@dataclass
class Tag:
    """标签"""
    name: str
    color: str = "#FFFFFF"
    description: str = ""
    
    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "name": self.name,
            "color": self.color,
            "description": self.description
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> 'Tag':
        """从字典创建"""
        return cls(
            name=data.get("name", ""),
            color=data.get("color", "#FFFFFF"),
            description=data.get("description", "")
        )
