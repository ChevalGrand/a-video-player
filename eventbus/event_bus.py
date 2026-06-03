"""事件总线 - 插件通信的核心"""

from typing import Callable
from collections import defaultdict
from dataclasses import dataclass, field

from eventbus.event_types import EventType


@dataclass
class Event:
    """事件数据类"""
    type: EventType
    data: dict = field(default_factory=dict)
    source: str = ""
    cancelled: bool = False
    
    def cancel(self):
        """取消事件传播"""
        self.cancelled = True


class EventBus:
    """事件总线 - 单例模式"""
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._handlers: dict[EventType, list[tuple[int, Callable]]] = defaultdict(list)
    
    def subscribe(self, event_type: EventType, handler: Callable, priority: int = 0):
        """订阅事件
        
        Args:
            event_type: 事件类型
            handler: 事件处理函数，签名: (event: Event) -> None
            priority: 优先级，数字越大越先执行
        """
        self._handlers[event_type].append((priority, handler))
        self._handlers[event_type].sort(key=lambda x: x[0], reverse=True)
    
    def unsubscribe(self, event_type: EventType, handler: Callable):
        """取消订阅"""
        self._handlers[event_type] = [
            (p, h) for p, h in self._handlers[event_type] if h != handler
        ]
    
    def emit(self, event: Event):
        """发布事件
        
        按优先级顺序调用所有订阅的处理器，
        如果事件被取消(cancelled)，则停止传播。
        """
        for _, handler in self._handlers.get(event.type, []):
            if event.cancelled:
                break
            try:
                handler(event)
            except Exception as e:
                print(f"Event handler error: {e}")
    
    def clear(self):
        """清除所有订阅"""
        self._handlers.clear()
    
    def clear_handlers(self, event_type: EventType):
        """清除指定事件的所有处理器"""
        self._handlers[event_type].clear()


def get_event_bus() -> EventBus:
    ...

    def clear_handlers(self, event_type: EventType):
