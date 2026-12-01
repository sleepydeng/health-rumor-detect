"""冒烟测试：包可导入、版本号与 pyproject 一致。

这个测试存在的意义不是验证逻辑，而是保证 CI 与协作环境是通的。
"""
import hrd


def test_version_is_pinned() -> None:
    assert hrd.__version__ == "0.1.0"
