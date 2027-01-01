#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0601
#include <windows.h>
#include <tlhelp32.h>

#include "../common/config.hpp"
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

// Live-verified Kirikiri Z ABI: MSVC virtual QueryFunctionsByNarrowString is
// reached as __cdecl with 'this' as the first stack argument.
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
static UINT_PTR g_timer = 0;
static FILETIME g_cfgWrite{};

static void logf(const char* fmt, ...) {
    chromasub::ensure_default_config(chromasub::config_path());
    FILE* f = fopen(chromasub::log_path().c_str(), "a");
    if (!f) return;
    SYSTEMTIME st{};
    GetLocalTime(&st);
    fprintf(f, "%04d-%02d-%02d %02d:%02d:%02d ", st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond);
    va_list ap;
    va_start(ap, fmt);
    vfprintf(f, fmt, ap);
    va_end(ap);
    fprintf(f, "\n");
    fclose(f);
}

static bool call_query_narrow(void* exporter, const char** names, void** funcs, unsigned int count) {
    void** vt = *(void***)exporter;
    fn_QueryNarrow fn = (fn_QueryNarrow)vt[1];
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

static void* find_exporter() {
    HMODULE hExe = GetModuleHandleW(nullptr);
    if (!hExe) return nullptr;

    fn_GetExp direct = (fn_GetExp)GetProcAddress(hExe, "TVPGetFunctionExporter");
    if (direct) {
        logf("Found TVPGetFunctionExporter via direct export");
        return direct();
    }

    auto* dos = (IMAGE_DOS_HEADER*)hExe;
    auto* nt = (IMAGE_NT_HEADERS*)((uint8_t*)hExe + dos->e_lfanew);
    uintptr_t exeBase = (uintptr_t)hExe;
    size_t exeSize = nt->OptionalHeader.SizeOfImage;
    logf("Main exe base=0x%08x size=0x%x (no exporter export)", (unsigned)exeBase, (unsigned)exeSize);

    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, GetCurrentProcessId());
    if (snap == INVALID_HANDLE_VALUE) return nullptr;

    std::unordered_map<uint32_t, int> counts;
    int pluginCount = 0;

    MODULEENTRY32W me;
    me.dwSize = sizeof(me);
    if (Module32FirstW(snap, &me)) {
        do {
            HMODULE hm = me.hModule;
            if (!hm || hm == hExe) continue;
            if (!GetProcAddress(hm, "V2Link")) continue;
            pluginCount++;
            if (pluginCount > 8) break;

            auto* pdos = (IMAGE_DOS_HEADER*)hm;
            if (pdos->e_magic != IMAGE_DOS_SIGNATURE) continue;
            auto* pnt = (IMAGE_NT_HEADERS*)((uint8_t*)hm + pdos->e_lfanew);
            auto* sec = IMAGE_FIRST_SECTION(pnt);
            std::vector<uint32_t> seen;
            for (WORD i = 0; i < pnt->FileHeader.NumberOfSections; ++i) {
                if (!(sec[i].Characteristics & IMAGE_SCN_MEM_WRITE)) continue;
                uint8_t* start = (uint8_t*)hm + sec[i].VirtualAddress;
                size_t len = sec[i].Misc.VirtualSize;
                if (len > 0x100000) len = 0x100000;
                for (size_t off = 0; off + 4 <= len; off += 4) {
                    uint32_t val = *(uint32_t*)(start + off);
                    if ((val & 3) == 0 && is_in_module(val, exeBase, exeSize)) {
                        seen.push_back(val);
                    }
                }
            }
            std::sort(seen.begin(), seen.end());
            seen.erase(std::unique(seen.begin(), seen.end()), seen.end());
            for (uint32_t v : seen) counts[v]++;
        } while (Module32NextW(snap, &me));
    }
    CloseHandle(snap);

    logf("Scanned %d V2Link plugins", pluginCount);
    int threshold = pluginCount >= 3 ? pluginCount - 1 : pluginCount;
    if (threshold <= 0) threshold = 1;
    for (auto& kv : counts) {
        if (kv.second < threshold) continue;
        uintptr_t p = kv.first;
        if (!is_readable_addr(p)) continue;
        uintptr_t vt = *(uintptr_t*)p;
        if (!is_in_module(vt, exeBase, exeSize) || !is_readable_addr(vt)) continue;
        uintptr_t fn0 = *(uintptr_t*)vt;
        uintptr_t fn1 = *(uintptr_t*)(vt + 4);
        if (!is_in_module(fn0, exeBase, exeSize) || !is_in_module(fn1, exeBase, exeSize)) continue;
        if (!is_code_addr(fn0) || !is_code_addr(fn1)) continue;

        const char* probeName = "iTJSDispatch2 * ::TVPGetScriptDispatch()";
        void* probeFn = nullptr;
        bool ok = call_query_narrow((void*)p, &probeName, &probeFn, 1);
        logf("Candidate exporter=0x%08x (hits=%d/%d) queryOk=%d fn=%p",
             (unsigned)p, kv.second, pluginCount, ok ? 1 : 0, probeFn);
        if (ok && probeFn) return (void*)p;
    }
    return nullptr;
}

static bool resolve_apis() {
    g_exporter = find_exporter();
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

static bool exec_tjs_utf8(const std::string& utf8) {
    if (!pTVPExecuteScript || !pTJSAllocVariantString) {
        logf("exec_tjs: missing API");
        return false;
    }
    std::wstring wcode = utf8_to_wide(utf8);
    ttstr_raw s;
    s.Ptr = pTJSAllocVariantString(wcode.c_str());
    logf("TVPExecuteScript %d wchars on thread %lu", (int)wcode.size(), GetCurrentThreadId());
    pTVPExecuteScript(&s, nullptr);
    return true;
}

static FILETIME config_mtime() {
    FILETIME ft{};
    WIN32_FILE_ATTRIBUTE_DATA fad{};
    std::wstring w = utf8_to_wide(chromasub::config_path());
    if (GetFileAttributesExW(w.c_str(), GetFileExInfoStandard, &fad)) {
        ft = fad.ftLastWriteTime;
    }
    return ft;
}

static std::string build_boot_script(bool reload_only) {
    chromasub::ensure_default_config(chromasub::config_path());
    chromasub::Config cfg;
    std::string err;
    if (!chromasub::load_config_file(chromasub::config_path(), cfg, err)) {
        cfg = chromasub::default_config();
    }
    g_cfgWrite = config_mtime();
    std::string tjs;
    tjs += "global.__ChromaSubBoot = ";
    tjs += chromasub::config_to_tjs_literal(cfg);
    tjs += ";\n";
    if (reload_only) {
        tjs += "try { if (typeof global.ChromaSub != \"undefined\" && ChromaSub !== void) ChromaSub.reload(global.__ChromaSubBoot); } catch (e) {}\n";
    } else {
        tjs += kChromasubRuntimeTjs;
    }
    return tjs;
}

static void ui_init() {
    exec_tjs_utf8(build_boot_script(false));
}

static void ui_reload() {
    exec_tjs_utf8(build_boot_script(true));
}

static void ui_unload() {
    exec_tjs_utf8(
        "try { if (typeof global.ChromaSub != \"undefined\" && ChromaSub !== void) ChromaSub.shutdown(); } catch (e) {}\n");
    if (g_hwnd && g_timer) {
        KillTimer(g_hwnd, g_timer);
        g_timer = 0;
    }
    if (g_hwnd && g_origWndProc) {
        SetWindowLongPtrW(g_hwnd, GWLP_WNDPROC, (LONG_PTR)g_origWndProc);
        g_origWndProc = nullptr;
        logf("Restored original WNDPROC");
    }
    InterlockedExchange(&g_ready, 0);
}

static LRESULT CALLBACK SubclassProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_CHROMASUB_PING) {
        return (LRESULT)CHROMASUB_PING_MAGIC;
    }
    if (msg == WM_CHROMASUB_INIT) {
        ui_init();
        return 1;
    }
    if (msg == WM_CHROMASUB_RELOAD) {
        ui_reload();
        return 1;
    }
    if (msg == WM_CHROMASUB_UNLOAD) {
        ui_unload();
        return 1;
    }
    if (msg == WM_TIMER && wp == 0x4353) {
        FILETIME now = config_mtime();
        if (CompareFileTime(&now, &g_cfgWrite) != 0) {
            logf("config.json changed; hot reload");
            ui_reload();
        }
        return 0;
    }
    WNDPROC orig = g_origWndProc;
    if (orig) return CallWindowProcW(orig, hwnd, msg, wp, lp);
    return DefWindowProcW(hwnd, msg, wp, lp);
}

static BOOL CALLBACK EnumWinCb(HWND hwnd, LPARAM lp) {
    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    if (pid != GetCurrentProcessId()) return TRUE;
    wchar_t cls[128] = {};
    GetClassNameW(hwnd, cls, 127);
    if (wcscmp(cls, CHROMASUB_WNDCLASS) == 0) {
        *(HWND*)lp = hwnd;
        return FALSE;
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
    g_hwnd = hwnd;
    WNDPROC prev = (WNDPROC)GetWindowLongPtrW(hwnd, GWLP_WNDPROC);
    g_origWndProc = prev;
    MemoryBarrier();
    WNDPROC actual = (WNDPROC)SetWindowLongPtrW(hwnd, GWLP_WNDPROC, (LONG_PTR)SubclassProc);
    if (actual && actual != SubclassProc) g_origWndProc = actual;
    logf("Subclassed HWND=%p orig=%p", hwnd, (void*)g_origWndProc);
    g_timer = SetTimer(hwnd, 0x4353, 1000, nullptr);
    InterlockedExchange(&g_ready, 1);
    return g_origWndProc != nullptr;
}

static DWORD WINAPI InitThread(LPVOID) {
    logf("=== chromasub_krkr.dll loaded PID=%lu ===", GetCurrentProcessId());
    if (!resolve_apis()) return 1;
    HWND hwnd = find_main_window();
    if (!hwnd) {
        logf("ERROR: TVPMainWindow not found");
        return 1;
    }
    subclass_window(hwnd);
    PostMessageW(hwnd, WM_CHROMASUB_INIT, 0, 0);
    return 0;
}

static void start_once() {
    if (InterlockedCompareExchange(&g_started, 1, 0) != 0) return;
    HANDLE h = CreateThread(nullptr, 0, InitThread, nullptr, 0, nullptr);
    if (h) CloseHandle(h);
}

extern "C" __declspec(dllexport) HRESULT __stdcall V2Link(void* exporter) {
    if (exporter && !g_exporter) g_exporter = exporter;
    start_once();
    return S_OK;
}

extern "C" __declspec(dllexport) HRESULT __stdcall V2Unlink() {
    if (g_hwnd) {
        SendMessageW(g_hwnd, WM_CHROMASUB_UNLOAD, 0, 0);
    }
    return S_OK;
}

extern "C" __declspec(dllexport) int __stdcall ChromaSub_Ping() {
    return g_ready ? (int)CHROMASUB_PING_MAGIC : 0;
}

BOOL WINAPI DllMain(HINSTANCE hinst, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        g_hinst = hinst;
        DisableThreadLibraryCalls(hinst);
        start_once();
    } else if (reason == DLL_PROCESS_DETACH) {
        if (g_hwnd && g_origWndProc) {
            SetWindowLongPtrW(g_hwnd, GWLP_WNDPROC, (LONG_PTR)g_origWndProc);
            g_origWndProc = nullptr;
        }
    }
    return TRUE;
}
