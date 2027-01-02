#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0601
#include <windows.h>
#include <tlhelp32.h>

#include "../common/config.hpp"
#include "../common/diag.hpp"
#include "../common/lifecycle.hpp"
#include "../common/protocol.hpp"
#include "embed_tjs.h"

#include <algorithm>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <unordered_map>
#include <vector>

static CONTEXT g_probeRecover{};
static volatile LONG g_probeArmed = 0;
static volatile LONG g_probeFaulted = 0;
static PVOID g_probeVeh = nullptr;

static LONG CALLBACK probe_veh(EXCEPTION_POINTERS* info) {
    if (!info || InterlockedCompareExchange(&g_probeArmed, 0, 1) != 1) {
        return EXCEPTION_CONTINUE_SEARCH;
    }
    InterlockedExchange(&g_probeFaulted, 1);
    *info->ContextRecord = g_probeRecover;
    return EXCEPTION_CONTINUE_EXECUTION;
}

static void ensure_probe_veh() {
    if (!g_probeVeh) g_probeVeh = AddVectoredExceptionHandler(1, probe_veh);
}

// Live-verified Kirikiri Z ABI, matching uploads/chromasub_probe.cpp:
//   QueryFunctionsByNarrowString: __cdecl, 'this' as the first stack argument
//   TJSAllocVariantString / TVPExecuteScript: __stdcall
//   ttstr is passed as a pointer to { Ptr } and is not released by the caller
//     (TVPExecuteScript takes const ttstr& and does not destroy the stack stub).
typedef bool(__cdecl* fn_QueryNarrow)(void* self, const char** name, void** function, unsigned int count);

struct ttstr_raw {
    void* Ptr;
};

typedef void*(__stdcall* fn_TJSAllocVariantString)(const wchar_t*);
typedef void(__stdcall* fn_TVPExecuteScript)(const ttstr_raw*, void*);
typedef void(__stdcall* fn_TVPExecuteExpression)(const ttstr_raw*, void*);
typedef void*(__stdcall* fn_TVPGetScriptDispatch)();
typedef void(__stdcall* fn_TVPAddLog)(const ttstr_raw*);
typedef void*(__stdcall* fn_GetExp)();

static void* g_exporter = nullptr;
static fn_TJSAllocVariantString pTJSAllocVariantString = nullptr;
static fn_TVPExecuteScript pTVPExecuteScript = nullptr;
static fn_TVPExecuteExpression pTVPExecuteExpression = nullptr;
static fn_TVPGetScriptDispatch pTVPGetScriptDispatch = nullptr;
static fn_TVPAddLog pTVPAddLog = nullptr;

static HWND g_hwnd = nullptr;
static volatile WNDPROC g_origWndProc = nullptr;
static HINSTANCE g_hinst = nullptr;
static volatile LONG g_started = 0;
static volatile LONG g_ready = 0;
static volatile LONG g_inTjs = 0;
static volatile LONG g_unloading = 0;
static volatile LONG g_altF8Held = 0;
static UINT_PTR g_timer = 0;
static FILETIME g_cfgWrite{};
static HANDLE g_initThread = nullptr;
static DWORD g_uiTid = 0;
static CRITICAL_SECTION g_logCs;
static volatile LONG g_logCsReady = 0;
static chromasub::PluginLifecycle g_life;

static void ensure_log_cs() {
    if (InterlockedCompareExchange(&g_logCsReady, 1, 0) == 0) {
        InitializeCriticalSection(&g_logCs);
        InterlockedExchange(&g_logCsReady, 2);
    } else {
        while (g_logCsReady != 2) Sleep(0);
    }
}

static void logf(const char* fmt, ...) {
    try {
        ensure_log_cs();
        EnterCriticalSection(&g_logCs);
        chromasub::ensure_default_config(chromasub::config_path());
        FILE* f = fopen(chromasub::log_path().c_str(), "a");
        if (f) {
            SYSTEMTIME st{};
            GetLocalTime(&st);
            fprintf(f, "%04d-%02d-%02d %02d:%02d:%02d ", st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute,
                    st.wSecond);
            va_list ap;
            va_start(ap, fmt);
            vfprintf(f, fmt, ap);
            va_end(ap);
            fprintf(f, "\n");
            fclose(f);
        }
        LeaveCriticalSection(&g_logCs);
    } catch (...) {
    }
}

static bool call_query_narrow(void* exporter, const char** names, void** funcs, unsigned int count) {
    if (!exporter || !names || !funcs || count == 0) return false;
    void** vt = *(void***)exporter;
    if (!vt) return false;
    fn_QueryNarrow fn = (fn_QueryNarrow)vt[1];
    if (!fn) return false;
    return fn(exporter, names, funcs, count);
}

static bool is_in_module(uintptr_t addr, uintptr_t base, size_t size) {
    return addr >= base && addr < base + size;
}

static bool is_code_addr(uintptr_t addr) {
    MEMORY_BASIC_INFORMATION mbi;
    if (!VirtualQuery((LPCVOID)addr, &mbi, sizeof(mbi))) return false;
    if (mbi.State != MEM_COMMIT) return false;
    DWORD p = mbi.Protect & 0xFF;
    return p == PAGE_EXECUTE || p == PAGE_EXECUTE_READ || p == PAGE_EXECUTE_READWRITE || p == PAGE_EXECUTE_WRITECOPY;
}

static bool is_readable_addr(uintptr_t addr) {
    MEMORY_BASIC_INFORMATION mbi;
    if (!VirtualQuery((LPCVOID)addr, &mbi, sizeof(mbi))) return false;
    if (mbi.State != MEM_COMMIT) return false;
    if (mbi.Protect & (PAGE_GUARD | PAGE_NOACCESS)) return false;
    return true;
}

static bool module_has_v2link(HMODULE hm) {
    return GetProcAddress(hm, "V2Link") || GetProcAddress(hm, "V2Link@4");
}

static bool is_chromasub_module(HMODULE hm) {
    wchar_t path[MAX_PATH] = {};
    DWORD n = GetModuleFileNameW(hm, path, MAX_PATH);
    if (!n || n >= MAX_PATH) return false;
    const wchar_t* base = path;
    for (DWORD i = 0; i < n; ++i) {
        if (path[i] == L'\\' || path[i] == L'/') base = path + i + 1;
    }
    return _wcsicmp(base, L"chromasub_krkr.dll") == 0 || _wcsicmp(base, L"chromasub_krkr64.dll") == 0;
}

static bool is_exec_section_addr(HMODULE mod, uintptr_t addr) {
    auto* dos = (IMAGE_DOS_HEADER*)mod;
    if (!mod || dos->e_magic != IMAGE_DOS_SIGNATURE) return false;
    auto* nt = (IMAGE_NT_HEADERS*)((uint8_t*)mod + dos->e_lfanew);
    auto* sec = IMAGE_FIRST_SECTION(nt);
    uintptr_t base = (uintptr_t)mod;
    for (WORD i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        if (!(sec[i].Characteristics & IMAGE_SCN_MEM_EXECUTE)) continue;
        uintptr_t start = base + sec[i].VirtualAddress;
        size_t len = sec[i].Misc.VirtualSize ? sec[i].Misc.VirtualSize : sec[i].SizeOfRawData;
        if (addr >= start && addr < start + len) return true;
    }
    return false;
}

static bool plausible_method_start(uintptr_t addr) {
    if (!is_readable_addr(addr)) return false;
    const uint8_t* b = (const uint8_t*)addr;
#ifdef _WIN64
    // Official 64-bit Kirikiri Z exporter methods save rdi/r12-r15 before the frame.
    if (b[0] == 0x40 && b[1] == 0x57 && b[2] == 0x41 && b[3] == 0x54 && b[4] == 0x41 && b[5] == 0x55 &&
        b[6] == 0x41 && b[7] == 0x56)
        return true;
    return false;
#else
    // Official 32-bit Kirikiri Z MSVC builds use an SEH frame on exporter methods.
    if (b[0] == 0x55 && b[1] == 0x8B && b[2] == 0xEC && b[3] == 0x6A && b[4] == 0xFF) return true;
    return false;
#endif
}

static bool looks_like_exporter(uintptr_t p, uintptr_t exeBase, size_t exeSize) {
    if ((p & (sizeof(void*) - 1)) != 0) return false;
    if (!is_readable_addr(p)) return false;
    uintptr_t vt = *(uintptr_t*)p;
    if (!is_in_module(vt, exeBase, exeSize) || !is_readable_addr(vt)) return false;
    HMODULE exe = (HMODULE)exeBase;
    if (is_exec_section_addr(exe, vt)) return false;
    uintptr_t fn0 = *(uintptr_t*)vt;
    uintptr_t fn1 = *(uintptr_t*)(vt + sizeof(void*));
    if ((fn0 & 1) || (fn1 & 1)) return false;
    if (!is_in_module(fn0, exeBase, exeSize) || !is_in_module(fn1, exeBase, exeSize)) return false;
    if (fn0 == fn1) return false;
    if (!is_exec_section_addr(exe, fn0) || !is_exec_section_addr(exe, fn1)) return false;
    if (!plausible_method_start(fn0) || !plausible_method_start(fn1)) return false;
    return is_code_addr(fn0) && is_code_addr(fn1);
}

static bool call_near_export_init(HMODULE exe, uint8_t* start, size_t off) {
    for (size_t back = 1; back <= 16 && off >= back; ++back) {
        size_t at = off - back;
        if (start[at] != 0xE8) continue;
        int32_t rel = *(int32_t*)(start + at + 1);
        uint8_t* target = start + at + 5 + rel;
        if (!is_exec_section_addr(exe, (uintptr_t)target) || !is_code_addr((uintptr_t)target)) continue;
        typedef void (*fn_Init)();
        ((fn_Init)target)();
        logf("Initialized export table via TVPInitExportFuncs=%p", target);
        return true;
    }
    return false;
}

static void* init_export_table(uintptr_t exporter, HMODULE exe) {
    auto* dos = (IMAGE_DOS_HEADER*)exe;
    auto* nt = (IMAGE_NT_HEADERS*)((uint8_t*)exe + dos->e_lfanew);
    auto* sec = IMAGE_FIRST_SECTION(nt);
    for (WORD i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        if (!(sec[i].Characteristics & IMAGE_SCN_MEM_EXECUTE)) continue;
        uint8_t* start = (uint8_t*)exe + sec[i].VirtualAddress;
        size_t len = sec[i].Misc.VirtualSize;
        if (len < 8) continue;
#ifdef _WIN64
        for (size_t off = 0; off + 7 <= len; ++off) {
            if (start[off] != 0x48 || start[off + 1] != 0x8D) continue;
            uint8_t modrm = start[off + 2];
            if (modrm != 0x05 && modrm != 0x0D && modrm != 0x15) continue;
            int32_t disp = *(int32_t*)(start + off + 3);
            uintptr_t target = (uintptr_t)(start + off + 7 + disp);
            if (target != exporter) continue;
            if (call_near_export_init(exe, start, off)) return (void*)exporter;
        }
#else
        uint32_t imm = (uint32_t)exporter;
        for (size_t off = 0; off + 5 <= len; ++off) {
            if (*(uint32_t*)(start + off + 1) != imm) continue;
            if (start[off] != 0xB8 && start[off] != 0x68) continue;
            if (call_near_export_init(exe, start, off)) return (void*)exporter;
        }
#endif
    }
    logf("TVPInitExportFuncs not found");
    return nullptr;
}

static void* probe_exporter(uintptr_t p, int hits, int pluginCount) {
    const char* probeName = "iTJSDispatch2 * ::TVPGetScriptDispatch()";
    void* probeFn = nullptr;
    uintptr_t vt = *(uintptr_t*)p;
    uintptr_t fn0 = *(uintptr_t*)vt;
    uintptr_t fn1 = *(uintptr_t*)(vt + sizeof(void*));
    logf("Probe begin exporter=%p vt=%p fn0=%p fn1=%p", (void*)p, (void*)vt, (void*)fn0, (void*)fn1);
    bool ok = call_query_narrow((void*)p, &probeName, &probeFn, 1);
    logf("Candidate exporter=%p (hits=%d/%d) queryOk=%d fn=%p fault=%d",
         (void*)p, hits, pluginCount, ok ? 1 : 0, probeFn, (int)g_probeFaulted);
    if (ok && probeFn && is_exec_section_addr(GetModuleHandleW(nullptr), (uintptr_t)probeFn)) return (void*)p;
    return nullptr;
}

static void collect_exe_pointers(HMODULE hm, uintptr_t exeBase, size_t exeSize,
                                 std::vector<uintptr_t>& seen) {
    auto* pdos = (IMAGE_DOS_HEADER*)hm;
    if (pdos->e_magic != IMAGE_DOS_SIGNATURE) return;
    auto* pnt = (IMAGE_NT_HEADERS*)((uint8_t*)hm + pdos->e_lfanew);
    auto* sec = IMAGE_FIRST_SECTION(pnt);
    const size_t stride = sizeof(void*);
    for (WORD i = 0; i < pnt->FileHeader.NumberOfSections; ++i) {
        if (!(sec[i].Characteristics & IMAGE_SCN_MEM_WRITE)) continue;
        uint8_t* start = (uint8_t*)hm + sec[i].VirtualAddress;
        size_t len = sec[i].Misc.VirtualSize;
        if (len > 0x100000) len = 0x100000;
        for (size_t off = 0; off + stride <= len; off += stride) {
            uintptr_t val = *(uintptr_t*)(start + off);
            if ((val & (stride - 1)) == 0 && is_in_module(val, exeBase, exeSize)) {
                seen.push_back(val);
            }
        }
    }
    std::sort(seen.begin(), seen.end());
    seen.erase(std::unique(seen.begin(), seen.end()), seen.end());
}

static void* find_exporter() {
    HMODULE hExe = GetModuleHandleW(nullptr);
    if (!hExe) return nullptr;

    fn_GetExp direct = (fn_GetExp)GetProcAddress(hExe, "TVPGetFunctionExporter");
    if (!direct) direct = (fn_GetExp)GetProcAddress(hExe, "_TVPGetFunctionExporter@0");
    if (direct) {
        logf("Found TVPGetFunctionExporter via direct export");
        return direct();
    }

    auto* dos = (IMAGE_DOS_HEADER*)hExe;
    auto* nt = (IMAGE_NT_HEADERS*)((uint8_t*)hExe + dos->e_lfanew);
    uintptr_t exeBase = (uintptr_t)hExe;
    size_t exeSize = nt->OptionalHeader.SizeOfImage;
    logf("Main exe base=%p size=0x%x (no exporter export)", (void*)exeBase, (unsigned)exeSize);

    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, GetCurrentProcessId());
    if (snap == INVALID_HANDLE_VALUE) return nullptr;

    std::unordered_map<uintptr_t, int> counts;
    int pluginCount = 0;

    MODULEENTRY32W me;
    me.dwSize = sizeof(me);
    if (Module32FirstW(snap, &me)) {
        do {
            HMODULE hm = me.hModule;
            if (!hm || hm == hExe) continue;
            if (is_chromasub_module(hm)) continue;
            if (!module_has_v2link(hm)) continue;
            pluginCount++;
            if (pluginCount > 8) break;

            std::vector<uintptr_t> seen;
            collect_exe_pointers(hm, exeBase, exeSize, seen);
            for (uintptr_t v : seen) counts[v]++;
        } while (Module32NextW(snap, &me));
    }
    CloseHandle(snap);

    logf("Scanned %d V2Link plugins", pluginCount);
    int threshold = pluginCount >= 3 ? pluginCount - 1 : pluginCount;
    if (threshold <= 0) threshold = 1;
    for (auto& kv : counts) {
        if (kv.second < threshold) continue;
        if (!looks_like_exporter(kv.first, exeBase, exeSize)) continue;
        if (void* found = probe_exporter(kv.first, kv.second, pluginCount)) return found;
    }

    auto* esec = IMAGE_FIRST_SECTION(nt);
    const size_t stride = sizeof(void*);
    int probed = 0;
    for (WORD i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        if (!(esec[i].Characteristics & IMAGE_SCN_MEM_WRITE)) continue;
        uint8_t* start = (uint8_t*)hExe + esec[i].VirtualAddress;
        size_t len = esec[i].Misc.VirtualSize;
        if (len > 0x100000) len = 0x100000;
        for (size_t off = 0; off + stride <= len; off += stride) {
            uintptr_t slot = (uintptr_t)(start + off);
            uintptr_t val = *(uintptr_t*)slot;
            uintptr_t cands[2] = {slot, val};
            for (uintptr_t p : cands) {
                if (!looks_like_exporter(p, exeBase, exeSize)) continue;
                if (++probed > 8) break;
                if (void* found = probe_exporter(p, 1, pluginCount)) {
                    logf("Found exporter by scanning main module");
                    return found;
                }
                if (void* inited = init_export_table(p, hExe)) {
                    if (void* found = probe_exporter((uintptr_t)inited, 1, pluginCount)) {
                        logf("Found exporter by scanning main module");
                        return found;
                    }
                }
                logf("Stopping exporter scan after first structured candidate");
                return nullptr;
            }
            if (probed > 32) break;
        }
        if (probed > 32) break;
    }
    logf("Main-module scan probed %d candidates", probed);
    return nullptr;
}

static bool resolve_apis() {
    g_exporter = nullptr;
    for (int attempt = 0; attempt < 3 && !g_exporter; ++attempt) {
        g_exporter = find_exporter();
        if (!g_exporter) Sleep(100);
    }
    if (!g_exporter) {
        logf("ERROR: Could not locate iTVPFunctionExporter");
        return false;
    }
    const char* names[] = {
        "iTJSDispatch2 * ::TVPGetScriptDispatch()",
        "tTJSVariantString * ::TJSAllocVariantString(const tjs_char *)",
        "void ::TVPExecuteScript(const ttstr &,tTJSVariant *)",
        "void ::TVPExecuteExpression(const ttstr &,tTJSVariant *)",
        "void ::TVPAddLog(const ttstr &)",
    };
    void* funcs[5] = {};
    call_query_narrow(g_exporter, names, funcs, 5);
    pTVPGetScriptDispatch = (fn_TVPGetScriptDispatch)funcs[0];
    pTJSAllocVariantString = (fn_TJSAllocVariantString)funcs[1];
    pTVPExecuteScript = (fn_TVPExecuteScript)funcs[2];
    pTVPExecuteExpression = (fn_TVPExecuteExpression)funcs[3];
    pTVPAddLog = (fn_TVPAddLog)funcs[4];
    logf("APIs resolved: ScriptDisp=%p AllocStr=%p ExecScript=%p ExecExpr=%p AddLog=%p",
         funcs[0], funcs[1], funcs[2], funcs[3], funcs[4]);
    return pTVPExecuteScript && pTJSAllocVariantString;
}

static std::wstring utf8_to_wide(const std::string& utf8) {
    int wlen = MultiByteToWideChar(CP_UTF8, 0, utf8.c_str(), (int)utf8.size(), nullptr, 0);
    std::wstring w(wlen, L'\0');
    if (wlen) MultiByteToWideChar(CP_UTF8, 0, utf8.c_str(), (int)utf8.size(), &w[0], wlen);
    return w;
}

static std::string tjs_escape_path(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '\\' || c == '"') {
            out.push_back('\\');
            out.push_back(static_cast<char>(c));
        } else {
            out.push_back(static_cast<char>(c));
        }
    }
    return out;
}

static bool on_ui_thread() {
    if (!g_hwnd) return false;
    DWORD ui = GetWindowThreadProcessId(g_hwnd, nullptr);
    return GetCurrentThreadId() == ui;
}

static bool exec_tjs_utf8(const std::string& utf8) {
    if (!pTVPExecuteScript || !pTJSAllocVariantString) {
        logf("exec_tjs: missing API");
        return false;
    }
    if (g_hwnd && !on_ui_thread()) {
        logf("exec_tjs: refused off UI thread (tid=%lu ui=%lu)", GetCurrentThreadId(), g_uiTid);
        return false;
    }
    if (InterlockedCompareExchange(&g_inTjs, 1, 0) != 0) {
        logf("exec_tjs: skipped re-entrant TVPExecuteScript");
        return false;
    }
    bool ok = false;
    try {
        std::wstring wcode = utf8_to_wide(utf8);
        if (wcode.empty() && !utf8.empty()) {
            logf("exec_tjs: UTF-8 conversion failed");
        } else {
            ttstr_raw s;
            s.Ptr = pTJSAllocVariantString(wcode.c_str());
            if (!s.Ptr) {
                logf("exec_tjs: TJSAllocVariantString returned null");
            } else {
                logf("TVPExecuteScript %d wchars on thread %lu", (int)wcode.size(), GetCurrentThreadId());
                // Same call shape as the zero-crash probe: stack ttstr_raw, null result, no Release.
                pTVPExecuteScript(&s, nullptr);
                ok = true;
            }
        }
    } catch (...) {
        logf("exec_tjs: C++ exception swallowed");
        ok = false;
    }
    InterlockedExchange(&g_inTjs, 0);
    return ok;
}

static FILETIME config_mtime() {
    FILETIME ft{};
    try {
        WIN32_FILE_ATTRIBUTE_DATA fad{};
        std::wstring w = utf8_to_wide(chromasub::config_path());
        if (GetFileAttributesExW(w.c_str(), GetFileExInfoStandard, &fad)) {
            ft = fad.ftLastWriteTime;
        }
    } catch (...) {
    }
    return ft;
}

// Register the bundled face only in this game process, once across config reloads.
static std::wstring g_fontPath;
static bool load_dialogue_font() {
    if (!g_fontPath.empty()) return true;
    wchar_t path[MAX_PATH];
    DWORD n = GetModuleFileNameW(g_hinst, path, MAX_PATH);
    if (!n || n >= MAX_PATH) return false;
    std::wstring file(path, n);
    file.resize(file.find_last_of(L"\\/") + 1);
    file += L"fonts\\SmileySans-Oblique.ttf";
    if (!AddFontResourceExW(file.c_str(), FR_PRIVATE, nullptr)) return false;
    g_fontPath.swap(file);
    return true;
}

#include "hair_picker.hpp"

static std::string build_boot_script() {
    chromasub::ensure_default_config(chromasub::config_path());
    chromasub::Config cfg;
    std::string err;
    if (!chromasub::load_config_file(chromasub::config_path(), cfg, err)) {
        cfg = chromasub::default_config();
    }
    g_cfgWrite = config_mtime();
    std::string logp = chromasub::log_path();
    std::string storage = chromasub::win_path_to_storage(logp);
    std::string tjs;
    tjs += "global.__ChromaSubBoot = ";
    tjs += chromasub::config_to_tjs_literal(cfg);
    tjs += ";\n";
    tjs += "global.__ChromaSubLogPath = \"";
    tjs += tjs_escape_path(logp);
    tjs += "\";\n";
    tjs += "global.__ChromaSubLogStorage = \"";
    tjs += tjs_escape_path(storage);
    tjs += "\";\n";
    // Always send the runtime. The TJS first-install guard reloads in place and
    // never installs drawName / processCh / drawText hooks a second time.
    tjs += load_dialogue_font() ? "global.__csSmiley = true;\n" : "global.__csSmiley = false;\n";
    tjs += "global.__csHairPath = \"" + tjs_escape_path(chromasub::win_path_to_storage(hair_path())) + "\";\n";
    tjs += "global.__csEditPath = \"" + tjs_escape_path(chromasub::win_path_to_storage(edit_path())) + "\";\n";
    tjs += kChromasubRuntimeTjs;
    return tjs;
}

static bool subclass_window(HWND hwnd);
static LRESULT CALLBACK SubclassProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp);

static bool run_runtime() {
    const auto path = chromasub::log_path() + ".ready";
    if (!DeleteFileA(path.c_str()) && GetLastError() != ERROR_FILE_NOT_FOUND) return false;
    if (!exec_tjs_utf8(build_boot_script())) return false;
    if (GetFileAttributesA(path.c_str()) != INVALID_FILE_ATTRIBUTES) {
        FILE* f = fopen(path.c_str(), "rb");
        char buf[16] = {};
        if (f) {
            fread(buf, 1, sizeof(buf) - 1, f);
            fclose(f);
        }
        logf("TJS receipt=%s", buf[0] ? buf : "(empty)");
        return true;
    }
    logf("No TJS receipt: see plugin.log.tjs");
    return false;
}

static void ui_init() {
    try {
        if (g_unloading || g_ready) return;
        if (g_life.phase == chromasub::PluginPhase::Idle || g_life.phase == chromasub::PluginPhase::Stopped) {
            g_life.begin_start();
        }
        if (!run_runtime()) {
            InterlockedExchange(&g_ready, 0);
            if (g_life.phase == chromasub::PluginPhase::Executing) g_life.end_reload();
            return;
        }
        g_life.note_hooks_installed();
        if (g_life.phase == chromasub::PluginPhase::Starting) g_life.mark_ready();
        InterlockedExchange(&g_ready, 1);
        logf("UI init complete phase=%s", chromasub::phase_name(g_life.phase));
    } catch (...) {
        logf("ui_init: C++ exception swallowed");
    }
}

static void ui_reload() {
    try {
        if (g_unloading) {
            logf("reload ignored: unloading");
            return;
        }
        if (g_hwnd && !g_life.wndproc_owned) {
            subclass_window(g_hwnd);
        }
        if (g_life.phase == chromasub::PluginPhase::Starting) {
            g_life.mark_ready();
        }
        if (!g_life.begin_reload()) {
            logf("reload ignored: phase=%s", chromasub::phase_name(g_life.phase));
            return;
        }
        if (!run_runtime()) {
            InterlockedExchange(&g_ready, 0);
            if (g_life.phase == chromasub::PluginPhase::Executing) g_life.end_reload();
            return;
        }
        g_life.note_hooks_installed();
        if (g_life.phase == chromasub::PluginPhase::Executing) g_life.end_reload();
        else if (g_life.phase == chromasub::PluginPhase::Starting) g_life.mark_ready();
        InterlockedExchange(&g_ready, 1);
        logf("UI reload complete count=%d", g_life.reload_count);
    } catch (...) {
        logf("ui_reload: C++ exception swallowed");
        if (g_life.phase == chromasub::PluginPhase::Executing) g_life.end_reload();
    }
}

static void restore_wndproc() {
    if (g_hwnd && g_timer) {
        KillTimer(g_hwnd, g_timer);
        g_timer = 0;
    }
    if (g_hwnd && g_origWndProc) {
        WNDPROC cur = (WNDPROC)GetWindowLongPtrW(g_hwnd, GWLP_WNDPROC);
        if (cur == SubclassProc) {
            SetWindowLongPtrW(g_hwnd, GWLP_WNDPROC, (LONG_PTR)g_origWndProc);
            logf("Restored original WNDPROC");
        }
        g_origWndProc = nullptr;
    }
    g_life.wndproc_owned = false;
}

static void ui_unload() {
    try {
        InterlockedExchange(&g_unloading, 1);
        g_life.begin_unload();
        if (pTVPExecuteScript) {
            exec_tjs_utf8(
                "try { if (typeof global.ChromaSub != \"undefined\" && ChromaSub !== void) ChromaSub.shutdown(); } catch "
                "(e) {}\n");
        }
        restore_wndproc();
        InterlockedExchange(&g_ready, 0);
        if (!g_fontPath.empty()) {
            RemoveFontResourceExW(g_fontPath.c_str(), FR_PRIVATE, nullptr);
            g_fontPath.clear();
        }
        g_life.end_unload();
        logf("UI unload complete");
    } catch (...) {
        restore_wndproc();
        InterlockedExchange(&g_ready, 0);
        logf("ui_unload: C++ exception swallowed");
    }
}

static bool alt_only_chord() {
    return (GetKeyState(VK_MENU) & 0x8000) && !(GetKeyState(VK_SHIFT) & 0x8000) &&
           !(GetKeyState(VK_CONTROL) & 0x8000);
}

static LRESULT CALLBACK SubclassProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    try {
        if (wp == VK_F8 || wp == VK_F9) {
            static volatile LONG altF9Held = 0;
            auto held = wp == VK_F8 ? &g_altF8Held : &altF9Held;
            if ((msg == WM_SYSKEYUP || msg == WM_KEYUP) && InterlockedExchange(held, 0)) return 0;
            if ((msg == WM_SYSKEYDOWN || msg == WM_KEYDOWN) && g_ready && !g_unloading &&
                GetForegroundWindow() == hwnd && alt_only_chord()) {
                InterlockedExchange(held, 1);
                if (!(lp & (1L << 30)) && !g_inTjs && !editingHair) {
                    if (wp == VK_F8) exec_tjs_utf8("global.ChromaSub.toggle();");
                    else {
                        InterlockedExchange(held, 0);
                        edit_hair(hwnd);
                    }
                }
                return 0;
            }
        }
        if (editingHair && (msg == WM_CHROMASUB_UNLOAD || msg == WM_CHROMASUB_RELOAD)) return 0;
        if (msg == WM_CHROMASUB_PING) {
            return g_ready ? (LRESULT)CHROMASUB_PING_MAGIC : 0;
        }
        if (msg == WM_CHROMASUB_INIT) {
            ui_init();
            return 1;
        }
        if (msg == WM_CHROMASUB_RELOAD) {
            ui_reload();
            return g_ready;
        }
        if (msg == WM_CHROMASUB_UNLOAD) {
            ui_unload();
            return 1;
        }
        if (msg == WM_TIMER && wp == 0x4353) {
            if (!editingHair && !g_unloading && !g_inTjs) {
                FILETIME now = config_mtime();
                if (CompareFileTime(&now, &g_cfgWrite) != 0) {
                    logf("config.json changed; hot reload");
                    ui_reload();
                }
            }
            return 0;
        }
    } catch (...) {
        // Never let a C++ exception cross the WndProc / MSVC boundary.
    }
    WNDPROC orig = g_origWndProc;
    if (orig && orig != SubclassProc) return CallWindowProcW(orig, hwnd, msg, wp, lp);
    return DefWindowProcW(hwnd, msg, wp, lp);
}

static BOOL CALLBACK EnumWinCb(HWND hwnd, LPARAM lp) {
    try {
        DWORD pid = 0;
        GetWindowThreadProcessId(hwnd, &pid);
        if (pid != GetCurrentProcessId()) return TRUE;
        wchar_t cls[128] = {};
        GetClassNameW(hwnd, cls, 127);
        if (chromasub_is_main_wndclass(cls)) {
            *(HWND*)lp = hwnd;
            return FALSE;
        }
    } catch (...) {
    }
    return TRUE;
}

static HWND find_main_window() {
    HWND hwnd = nullptr;
    for (int i = 0; i < 50 && !hwnd; ++i) {
        EnumWindows(EnumWinCb, (LPARAM)&hwnd);
        if (!hwnd) Sleep(100);
    }
    return hwnd;
}

static bool subclass_window(HWND hwnd) {
    if (!hwnd) return false;
    WNDPROC cur = (WNDPROC)GetWindowLongPtrW(hwnd, GWLP_WNDPROC);
    if (cur == SubclassProc && g_origWndProc) {
        g_hwnd = hwnd;
        g_uiTid = GetWindowThreadProcessId(hwnd, nullptr);
        g_life.note_subclass();
        logf("Subclass skipped: already owned HWND=%p orig=%p", hwnd, (void*)g_origWndProc);
        if (!g_timer) g_timer = SetTimer(hwnd, 0x4353, 1000, nullptr);
        return true;
    }
    g_hwnd = hwnd;
    g_uiTid = GetWindowThreadProcessId(hwnd, nullptr);
    WNDPROC prev = cur;
    if (!prev || prev == SubclassProc) {
        logf("ERROR: cannot subclass, unexpected WNDPROC=%p", (void*)prev);
        return false;
    }
    g_origWndProc = prev;
    MemoryBarrier();
    WNDPROC actual = (WNDPROC)SetWindowLongPtrW(hwnd, GWLP_WNDPROC, (LONG_PTR)SubclassProc);
    if (actual && actual != SubclassProc) g_origWndProc = actual;
    if (!g_life.note_subclass()) {
        logf("ERROR: duplicate subclass attempt blocked");
    }
    logf("Subclassed HWND=%p orig=%p uiTid=%lu", hwnd, (void*)g_origWndProc, g_uiTid);
    if (!g_timer) g_timer = SetTimer(hwnd, 0x4353, 1000, nullptr);
    return g_origWndProc != nullptr;
}

static DWORD WINAPI InitThread(LPVOID) {
    try {
        logf("=== chromasub_krkr.dll loaded PID=%lu ===", GetCurrentProcessId());
        g_life.begin_start();
        if (!resolve_apis()) return 1;
        HWND hwnd = find_main_window();
        if (!hwnd) {
            logf("ERROR: Kirikiri main window not found");
            return 1;
        }
        if (!subclass_window(hwnd)) return 1;
        PostMessageW(hwnd, WM_CHROMASUB_INIT, 0, 0);
        return 0;
    } catch (...) {
        logf("InitThread: C++ exception swallowed");
        return 1;
    }
}

static void start_once() {
    if (InterlockedCompareExchange(&g_started, 1, 0) != 0) {
        // Already started: if the window was unsubclassed by a previous unload
        // without FreeLibrary, restore subclassing on the UI thread via INIT.
        try {
            InterlockedExchange(&g_unloading, 0);
            if (g_hwnd) {
                WNDPROC cur = (WNDPROC)GetWindowLongPtrW(g_hwnd, GWLP_WNDPROC);
                if (cur != SubclassProc) {
                    g_life.begin_start();
                    subclass_window(g_hwnd);
                    PostMessageW(g_hwnd, WM_CHROMASUB_INIT, 0, 0);
                }
            }
        } catch (...) {
        }
        return;
    }
    InterlockedExchange(&g_unloading, 0);
    HANDLE h = CreateThread(nullptr, 0, InitThread, nullptr, 0, nullptr);
    if (h) {
        g_initThread = h;  // native Win32 thread; never joinable C++ thread objects
    }
}

extern "C" __declspec(dllexport) HRESULT __stdcall V2Link(void* exporter) {
    try {
        if (exporter && !g_exporter) g_exporter = exporter;
        start_once();
        return S_OK;
    } catch (...) {
        return S_OK;
    }
}

extern "C" __declspec(dllexport) HRESULT __stdcall V2Unlink() {
    try {
        if (g_hwnd) {
            SendMessageW(g_hwnd, WM_CHROMASUB_UNLOAD, 0, 0);
        }
        return S_OK;
    } catch (...) {
        return S_OK;
    }
}

extern "C" __declspec(dllexport) int __stdcall ChromaSub_Ping() {
    try {
        return g_ready ? (int)CHROMASUB_PING_MAGIC : 0;
    } catch (...) {
        return 0;
    }
}

extern "C" __declspec(dllexport) int __stdcall ChromaSub_Start() {
    try {
        start_once();
        return g_ready ? (int)CHROMASUB_PING_MAGIC : 1;
    } catch (...) {
        return 0;
    }
}

BOOL WINAPI DllMain(HINSTANCE hinst, DWORD reason, LPVOID) {
    try {
        if (reason == DLL_PROCESS_ATTACH) {
            g_hinst = hinst;
            DisableThreadLibraryCalls(hinst);
            start_once();
        } else if (reason == DLL_PROCESS_DETACH) {
            // Restore WNDPROC only if the UI thread did not already do so.
            // Never throw, never join threads, never run TJS from DllMain.
            if (g_hwnd && g_origWndProc) {
                WNDPROC cur = (WNDPROC)GetWindowLongPtrW(g_hwnd, GWLP_WNDPROC);
                if (cur == SubclassProc) {
                    SetWindowLongPtrW(g_hwnd, GWLP_WNDPROC, (LONG_PTR)g_origWndProc);
                }
                g_origWndProc = nullptr;
            }
            if (g_initThread) {
                CloseHandle(g_initThread);
                g_initThread = nullptr;
            }
        }
    } catch (...) {
    }
    return TRUE;
}
