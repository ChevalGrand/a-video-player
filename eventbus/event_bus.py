"""事件总线 - 插件通信的核心"""

import threading
import logging
from typing import Callable
from collections import defaultdict
from dataclasses import dataclass, field

from eventbus.event_types import EventType

_log = logging.getLogger("vpp.eventbus")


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
    """事件总线 - 单例模式（线程安全）
    
    所有订阅/退订/发布操作均受 RLock 保护。
    emit 时取 handler 快照后释放锁再迭代，避免迭代中修改列表。
    """
    
    _instance = None
    _instance_lock = threading.Lock()
    
    def __new__(cls):
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._handlers: dict[EventType, list[tuple[int, Callable]]] = defaultdict(list)
        self._lock = threading.RLock()
        # 递归防护：记录每个线程正在 emit 的 (event_type, handler) 对
        self._emitting = threading.local()
    
    def subscribe(self, event_type: EventType, handler: Callable, priority: int = 0):
        """订阅事件
        
        Args:
            event_type: 事件类型
            handler: 事件处理函数，签名: (event: Event) -> None
            priority: 优先级，数字越大越先执行
        """
        with self._lock:
            self._handlers[event_type].append((priority, handler))
            self._handlers[event_type].sort(key=lambda x: x[0], reverse=True)
    
    def unsubscribe(self, event_type: EventType, handler: Callable):
        """取消订阅"""
        with self._lock:
            self._handlers[event_type] = [
                (p, h) for p, h in self._handlers[event_type] if h != handler
            ]
    
    def emit(self, event: Event):
        """发布事件
        
        按优先级顺序调用所有订阅的处理器，
        如果事件被取消(cancelled)，则停止传播。
        
        线程安全：取 handler 快照后释放锁再迭代；
        递归防护：同一 handler 递归 emit 同类型事件时跳过。
        """
        # 取快照（E2：避免迭代中修改 list）
        with self._lock:
            handlers = list(self._handlers.get(event.type, []))
        
        # 递归防护（E3）
        if not hasattr(self._emitting, 'active'):
            self._emitting.active = set()
        active = self._emitting.active
        
        for _, handler in handlers:
            if event.cancelled:
                break
            key = (event.type, id(handler))
            if key in active:
                # 自递归 emit 同类型事件，跳过避免死循环
                continue
            active.add(key)
            try:
                handler(event)
            except Exception as e:
                _log.exception("Event handler error (type=%s): %s", event.type, e)
            finally:
                active.discard(key)
    
    def clear(self):
        """清除所有订阅"""
        with self._lock:
            self._handlers.clear()
    
    def clear_handlers(self, event_type: EventType):
        """清除指定事件的所有处理器"""
        with self._lock:
            if event_type in self._handlers:
                self._handlers[event_type].clear()
