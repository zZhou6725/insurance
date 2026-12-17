from typing import TypeVar,Generic
from pydantic import BaseModel, ConfigDict


# 数据校验的基类
class BaseSchemas(BaseModel):
    # 可以让BaseModel 校验字段时不仅可以基于dict获取属性，还可以基于类的字段获取属性
    # 因此只要类 A 和 类B的属性一样， 就可以把类 A 的属性直接赋给 类 B
    model_config = ConfigDict(from_attributes=True)


# 定义一个通用范型
T = TypeVar("T")

class PageResult(BaseSchemas, Generic[T]):
    items: list[T]
    page: int
    page_size: int
    total: int