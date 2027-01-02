# ChromaSub native Kirikiri plugin
# Cross-compile: i686-w64-mingw32-g++ and x86_64-w64-mingw32-g++
# Host tests: g++ / python3

ROOT := $(abspath .)
DIST := $(ROOT)/dist
BUILD := $(ROOT)/build

CXX_HOST ?= g++
CXX_WIN ?= i686-w64-mingw32-g++
CXX_WIN64 ?= x86_64-w64-mingw32-g++
OBJDUMP_WIN ?= i686-w64-mingw32-objdump

HOST_FLAGS := -std=c++17 -O0 -g -Wall -Wextra -Isrc
WIN_FLAGS := -std=c++17 -Os -s -Wall -Wextra -Wno-cast-function-type -Isrc -D_WIN32_WINNT=0x0601
STATIC := -static -static-libgcc -static-libstdc++
WIN_LIBS := -luser32 -lgdi32 -lcomdlg32 -lkernel32

COMMON_SRC := src/common/color.cpp src/common/config.cpp src/common/json.cpp src/common/kanji.cpp src/common/diag.cpp src/common/lifecycle.cpp

.PHONY: all windows windows64 test clean embed check-static

all: windows test

embed: src/plugin/embed_tjs.h

src/plugin/embed_tjs.h: tjs/chromasub_runtime.tjs src/plugin/embed_tjs.py fonts/SmileySans-Oblique.ttf
	python3 src/plugin/embed_tjs.py

$(BUILD) $(DIST):
	mkdir -p $@

windows: embed | $(DIST)
	mkdir -p $(DIST)/fonts
	cp fonts/SmileySans-Oblique.ttf fonts/LICENSE $(DIST)/fonts/
	$(CXX_WIN) $(WIN_FLAGS) -shared -o $(DIST)/chromasub_krkr.dll \
		src/plugin/chromasub_krkr.cpp $(COMMON_SRC) \
		src/plugin/chromasub_krkr.def \
		$(STATIC) $(WIN_LIBS) -Wl,--kill-at -Wl,--enable-stdcall-fixup
	$(CXX_WIN) $(WIN_FLAGS) -municode -mconsole -o $(DIST)/chromasub_loader.exe \
		src/loader/chromasub_loader.cpp $(COMMON_SRC) \
		$(STATIC) $(WIN_LIBS)
	@echo "Built $(DIST)/chromasub_krkr.dll and $(DIST)/chromasub_loader.exe"

windows64: embed | $(DIST)
	mkdir -p $(DIST)/fonts
	cp fonts/SmileySans-Oblique.ttf fonts/LICENSE $(DIST)/fonts/
	$(CXX_WIN64) $(WIN_FLAGS) -shared -o $(DIST)/chromasub_krkr64.dll \
		src/plugin/chromasub_krkr.cpp $(COMMON_SRC) \
		src/plugin/chromasub_krkr.def \
		$(STATIC) $(WIN_LIBS) -Wl,--kill-at -Wl,--enable-stdcall-fixup
	$(CXX_WIN64) $(WIN_FLAGS) -municode -mconsole -o $(DIST)/chromasub_loader64.exe \
		src/loader/chromasub_loader.cpp $(COMMON_SRC) \
		$(STATIC) $(WIN_LIBS)
	@echo "Built $(DIST)/chromasub_krkr64.dll and $(DIST)/chromasub_loader64.exe"

check-static: windows
	@echo "DLL imports:"; $(OBJDUMP_WIN) -p $(DIST)/chromasub_krkr.dll | grep "DLL Name" || true
	@echo "EXE imports:"; $(OBJDUMP_WIN) -p $(DIST)/chromasub_loader.exe | grep "DLL Name" || true
	@$(OBJDUMP_WIN) -p $(DIST)/chromasub_krkr.dll | grep -qi "libgcc\\|libstdc++\\|libwinpthread" && exit 1 || true
	@$(OBJDUMP_WIN) -p $(DIST)/chromasub_loader.exe | grep -qi "libgcc\\|libstdc++\\|libwinpthread" && exit 1 || true
	@file $(DIST)/chromasub_krkr.dll $(DIST)/chromasub_loader.exe

test: | $(BUILD)
	$(CXX_HOST) $(HOST_FLAGS) -o $(BUILD)/chromasub_tests tests/test_main.cpp $(COMMON_SRC)
	$(BUILD)/chromasub_tests
	python3 tests/test_tjs_runtime.py
	python3 src/plugin/embed_tjs.py
	@test -s src/plugin/embed_tjs.h

clean:
	rm -rf $(BUILD) $(DIST) src/plugin/embed_tjs.h
