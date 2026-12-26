"""冒烟测试：不依赖 pytest，直接 python3 tests/test_smoke.py 也能跑。"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAILED = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name} {detail}")
        FAILED.append(name)


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], cwd=str(ROOT),
                          capture_output=True, text=True, timeout=120)


def test_registry() -> None:
    sys.path.insert(0, str(ROOT))
    from linux import tasks as lt  # noqa: F401
    from linux.registry import REGISTRY as LR
    from windows import tasks as wt  # noqa: F401
    from windows.registry import REGISTRY as WR

    check("linux 任务已注册", len(LR) >= 15, f"实际 {len(LR)}")
    check("windows 任务已注册", len(WR) >= 8, f"实际 {len(WR)}")
    check("linux.init 存在", "init" in LR)
    check("linux service.create 存在", "service.create" in LR)
    check("windows.activate 存在", "activate" in WR)


def test_isolation() -> None:
    """静态检查：两边互相不许 import。"""
    def imports_of(root: str) -> set:
        found = set()
        for py in (ROOT / root).rglob("*.py"):
            tree = ast.parse(py.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    found.update(a.name.split(".")[0] for a in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    found.add(node.module.split(".")[0])
        return found

    check("linux/ 不 import windows", "windows" not in imports_of("linux"))
    check("windows/ 不 import linux", "linux" not in imports_of("windows"))


def test_cli() -> None:
    r = run("-m", "linux.bin", "--help")
    check("linux --help", r.returncode == 0 and "mytool" in r.stdout, r.stderr[:200])

    r = run("-m", "linux.bin", "init", "--dry-run")
    check("linux init dry-run", r.returncode == 0 and "dry" in r.stdout, r.stderr[:300])
    check("init 展示 11 个答案", r.stdout.count("n") >= 10 and "swap(MB)" in r.stdout)
    check("init dry-run 不执行", "将执行" in r.stdout)

    r = run("-m", "linux.bin", "service", "create", "--name", "t", "--exec", "/bin/true",
                       "--dry-run")
    check("systemd unit 生成", r.returncode == 0 and "/etc/systemd/system/t.service" in r.stdout,
          r.stderr[:300])

    r = run("-m", "windows.bin", "activate", "--method", "kms", "--kms-host", "kms.test",
                       "--dry-run")
    check("activate 生成脚本", r.returncode == 0 and "W269N-WFGWX" in r.stdout, r.stderr[:300])
    check("activate 内容完整", "/skms" in r.stdout and "kms.test" in r.stdout)

    r = run("-m", "windows.bin", "activate", "--method", "check", "--dry-run")
    check("activate check", r.returncode == 0)


def main() -> int:
    for fn in (test_registry, test_isolation, test_cli):
        print(f"\n[{fn.__name__}]")
        fn()
    print()
    if FAILED:
        print(f"失败 {len(FAILED)}: {', '.join(FAILED)}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
