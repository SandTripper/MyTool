"""导入即注册（PyInstaller 依赖这条静态导入链）。"""

from windows.tasks import doctor   # noqa: F401
from windows.tasks import activate # noqa: F401
from windows.tasks import init     # noqa: F401
from windows.tasks import service  # noqa: F401
from windows.tasks import debloat  # noqa: F401
from windows.tasks import defender # noqa: F401
