.PHONY: all linux windows clean test lint

all:
	python3 build.py all

linux:
	python3 build.py linux

windows:
	python3 build.py windows

clean:
	rm -rf dist build/tmp

test:
	python3 -m pytest tests -q 2>/dev/null || python3 tests/test_smoke.py

lint:
	python3 -m py_compile linux/bin.py windows/bin.py
