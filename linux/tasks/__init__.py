"""导入即注册。新增模块务必加到这里，PyInstaller 靠这个静态导入链收集代码。"""

from linux.tasks import doctor  # noqa: F401
from linux.tasks import pkg     # noqa: F401
from linux.tasks import service # noqa: F401
from linux.tasks import init    # noqa: F401
from linux.tasks import net     # noqa: F401
from linux.tasks import sec     # noqa: F401
from linux.tasks import user    # noqa: F401
from linux.tasks import docker  # noqa: F401
from linux.tasks import wireguard  # noqa: F401
