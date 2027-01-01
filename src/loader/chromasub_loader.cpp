#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0601
#include <windows.h>
#include <tlhelp32.h>

#include "../common/config.hpp"
#include "../common/protocol.hpp"

#include <cstdio>
#include <string>
#include <vector>

namespace {

void print_utf8(const std::string& s) {
    HANDLE h = GetStdHandle(STD_OUTPUT_HANDLE);
    if (!h || h == INVALID_HANDLE_VALUE) {
        std::fputs(s.c_str(), stdout);
        return;
    }
    int wlen = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), (int)s.size(), nullptr, 0);
    std::wstring w(wlen, L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.c_str(), (int)s.size(), &w[0], wlen);
    DWORD written = 0;
    if (!WriteConsoleW(h, w.c_str(), (DWORD)w.size(), &written, nullptr)) {
        std::fputs(s.c_str(), stdout);
    }
}

void println(const std::string& s) { print_utf8(s + "\n"); }

std::string wide_to_utf8(const std::wstring& w) {
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    std::string s(n, '\0');
    if (n) WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), &s[0], n, nullptr, nullptr);
    return s;
}

std::wstring loader_dir() {
    wchar_t buf[MAX_PATH] = {};
    GetModuleFileNameW(nullptr, buf, MAX_PATH);
    std::wstring p(buf);
    size_t slash = p.find_last_of(L"\\/");
    if (slash == std::wstring::npos) return L".";
    return p.substr(0, slash);
}

std::wstring default_dll_path() {
    return loader_dir() + L"\\" + CHROMASUB_DLL_NAME;
}

bool is_32bit_process(HANDLE proc) {
    SYSTEM_INFO si{};
    GetNativeSystemInfo(&si);
    if (si.wProcessorArchitecture == PROCESSOR_ARCHITECTURE_INTEL) return true;
    BOOL wow = FALSE;
    if (!IsWow64Process(proc, &wow)) return false;
    return wow == TRUE;
}

struct FoundWindow {
    HWND hwnd = nullptr;
    DWORD pid = 0;
};

BOOL CALLBACK EnumFindKrkr(HWND hwnd, LPARAM lp) {
    try {
        auto* found = reinterpret_cast<std::vector<FoundWindow>*>(lp);
        if (!IsWindowVisible(hwnd)) return TRUE;
        wchar_t cls[128] = {};
        GetClassNameW(hwnd, cls, 127);
        if (wcscmp(cls, CHROMASUB_WNDCLASS) != 0) return TRUE;
        DWORD pid = 0;
        GetWindowThreadProcessId(hwnd, &pid);
        found->push_back(FoundWindow{hwnd, pid});
    } catch (...) {
    }
    return TRUE;
}

std::vector<FoundWindow> find_krkr_windows() {
    std::vector<FoundWindow> found;
    EnumWindows(EnumFindKrkr, reinterpret_cast<LPARAM>(&found));
    return found;
}

HWND find_window_for_pid(DWORD pid) {
    auto all = find_krkr_windows();
    for (auto& w : all) {
        if (w.pid == pid) return w.hwnd;
    }
    return nullptr;
}

bool module_loaded(DWORD pid, const wchar_t* name) {
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid);
    if (snap == INVALID_HANDLE_VALUE) return false;
    MODULEENTRY32W me{};
    me.dwSize = sizeof(me);
    bool ok = false;
    if (Module32FirstW(snap, &me)) {
        do {
            if (_wcsicmp(me.szModule, name) == 0) {
                ok = true;
                break;
            }
        } while (Module32NextW(snap, &me));
    }
    CloseHandle(snap);
    return ok;
}

HMODULE remote_module(DWORD pid, const wchar_t* name) {
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid);
    if (snap == INVALID_HANDLE_VALUE) return nullptr;
    MODULEENTRY32W me{};
    me.dwSize = sizeof(me);
    HMODULE found = nullptr;
    if (Module32FirstW(snap, &me)) {
        do {
            if (_wcsicmp(me.szModule, name) == 0) {
                found = me.hModule;
                break;
            }
        } while (Module32NextW(snap, &me));
    }
    CloseHandle(snap);
    return found;
}

int count_v2link_plugins(DWORD pid) {
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid);
    if (snap == INVALID_HANDLE_VALUE) return 0;
    MODULEENTRY32W me{};
    me.dwSize = sizeof(me);
    int n = 0;
    if (Module32FirstW(snap, &me)) {
        do {
            std::wstring mod = me.szModule;
            if (mod.size() >= 4) {
                auto ext = mod.substr(mod.size() - 4);
                if (_wcsicmp(ext.c_str(), L".dll") == 0 || _wcsicmp(ext.c_str(), L".tpm") == 0) n++;
            }
        } while (Module32NextW(snap, &me));
    }
    CloseHandle(snap);
    return n;
}

bool inject_dll(DWORD pid, const std::wstring& dllPath) {
    HANDLE proc = OpenProcess(PROCESS_CREATE_THREAD | PROCESS_QUERY_INFORMATION | PROCESS_VM_OPERATION |
                                  PROCESS_VM_WRITE | PROCESS_VM_READ,
                              FALSE, pid);
    if (!proc) {
        println("OpenProcess 失败: " + std::to_string(GetLastError()));
        return false;
    }
    if (!is_32bit_process(proc)) {
        println("目标进程不是 32 位 Kirikiri，已跳过。");
        CloseHandle(proc);
        return false;
    }
    size_t bytes = (dllPath.size() + 1) * sizeof(wchar_t);
    void* remote = VirtualAllocEx(proc, nullptr, bytes, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!remote) {
        println("VirtualAllocEx 失败");
        CloseHandle(proc);
        return false;
    }
    WriteProcessMemory(proc, remote, dllPath.c_str(), bytes, nullptr);
    HMODULE k32 = GetModuleHandleW(L"kernel32.dll");
    auto load = reinterpret_cast<LPTHREAD_START_ROUTINE>(GetProcAddress(k32, "LoadLibraryW"));
    HANDLE th = CreateRemoteThread(proc, nullptr, 0, load, remote, 0, nullptr);
    if (!th) {
        println("CreateRemoteThread 失败: " + std::to_string(GetLastError()));
        VirtualFreeEx(proc, remote, 0, MEM_RELEASE);
        CloseHandle(proc);
        return false;
    }
    DWORD wait = WaitForSingleObject(th, 8000);
    DWORD exitCode = 0;
    GetExitCodeThread(th, &exitCode);
    CloseHandle(th);
    if (wait == WAIT_OBJECT_0) {
        VirtualFreeEx(proc, remote, 0, MEM_RELEASE);
    }
    // If LoadLibrary is still running, leak the remote path buffer rather than
    // freeing memory the game thread is still reading.
    CloseHandle(proc);
    if (wait != WAIT_OBJECT_0 || !exitCode) {
        println("LoadLibraryW 注入失败");
        return false;
    }
    return true;
}

bool free_dll(DWORD pid) {
    HMODULE remote = remote_module(pid, CHROMASUB_DLL_NAME);
    if (!remote) return true;  // already detached
    HANDLE proc = OpenProcess(PROCESS_CREATE_THREAD | PROCESS_QUERY_INFORMATION | PROCESS_VM_OPERATION |
                                  PROCESS_VM_WRITE | PROCESS_VM_READ,
                              FALSE, pid);
    if (!proc) return false;
    HMODULE k32 = GetModuleHandleW(L"kernel32.dll");
    auto freelib = reinterpret_cast<LPTHREAD_START_ROUTINE>(GetProcAddress(k32, "FreeLibrary"));
    HANDLE th = CreateRemoteThread(proc, nullptr, 0, freelib, remote, 0, nullptr);
    if (!th) {
        CloseHandle(proc);
        return false;
    }
    DWORD wait = WaitForSingleObject(th, 8000);
    CloseHandle(th);
    CloseHandle(proc);
    if (wait != WAIT_OBJECT_0) return false;
    return !module_loaded(pid, CHROMASUB_DLL_NAME);
}

LRESULT send_msg(HWND hwnd, UINT msg) {
    DWORD_PTR result = 0;
    if (!hwnd) return 0;
    SendMessageTimeoutW(hwnd, msg, 0, 0, SMTO_ABORTIFHUNG, 8000, &result);
    return (LRESULT)result;
}

bool wait_until_ready(DWORD pid, int timeoutMs) {
    DWORD start = GetTickCount();
    while (GetTickCount() - start < (DWORD)timeoutMs) {
        HWND hwnd = find_window_for_pid(pid);
        if (hwnd && count_v2link_plugins(pid) >= 1) return true;
        Sleep(200);
    }
    return find_window_for_pid(pid) != nullptr;
}

bool wait_for_ping(DWORD pid, int attempts) {
    for (int i = 0; i < attempts; ++i) {
        HWND hwnd = find_window_for_pid(pid);
        if (hwnd && send_msg(hwnd, WM_CHROMASUB_PING) == (LRESULT)CHROMASUB_PING_MAGIC) return true;
        Sleep(100);
    }
    return false;
}

bool wait_for_unready(DWORD pid, int attempts) {
    for (int i = 0; i < attempts; ++i) {
        HWND hwnd = find_window_for_pid(pid);
        if (!hwnd) return true;
        if (send_msg(hwnd, WM_CHROMASUB_PING) != (LRESULT)CHROMASUB_PING_MAGIC) return true;
        Sleep(50);
    }
    return false;
}

DWORD pid_from_launch(const std::wstring& path) {
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    std::wstring cmd = L"\"" + path + L"\"";
    std::wstring dir = path;
    size_t slash = dir.find_last_of(L"\\/");
    if (slash != std::wstring::npos) dir = dir.substr(0, slash);
    std::vector<wchar_t> mutableCmd(cmd.begin(), cmd.end());
    mutableCmd.push_back(0);
    if (!CreateProcessW(path.c_str(), mutableCmd.data(), nullptr, nullptr, FALSE, 0, nullptr,
                        dir.empty() ? nullptr : dir.c_str(), &si, &pi)) {
        println("CreateProcess 失败: " + std::to_string(GetLastError()));
        return 0;
    }
    CloseHandle(pi.hThread);
    DWORD launched = pi.dwProcessId;
    CloseHandle(pi.hProcess);

    DWORD start = GetTickCount();
    while (GetTickCount() - start < 45000) {
        auto wins = find_krkr_windows();
        for (auto& w : wins) {
            HANDLE proc = OpenProcess(PROCESS_QUERY_INFORMATION, FALSE, w.pid);
            if (!proc) continue;
            bool ok32 = is_32bit_process(proc);
            CloseHandle(proc);
            if (ok32) return w.pid;
        }
        Sleep(250);
    }
    return launched;
}

void usage() {
    println("ChromaSub 32-bit Kirikiri loader");
    println("用法:");
    println("  chromasub_loader.exe --attach");
    println("  chromasub_loader.exe --pid <pid>");
    println("  chromasub_loader.exe --launch \"D:\\\\path\\\\game.exe\"");
    println("  chromasub_loader.exe --reload");
    println("  chromasub_loader.exe --detach");
    println("配置文件: %APPDATA%\\ChromaSub\\config.json");
}

bool pick_target(DWORD explicitPid, DWORD& pid, HWND& hwnd) {
    if (explicitPid) {
        pid = explicitPid;
        hwnd = find_window_for_pid(pid);
        return hwnd != nullptr;
    }
    auto wins = find_krkr_windows();
    for (auto& w : wins) {
        HANDLE proc = OpenProcess(PROCESS_QUERY_INFORMATION, FALSE, w.pid);
        if (!proc) continue;
        bool ok32 = is_32bit_process(proc);
        CloseHandle(proc);
        if (ok32) {
            pid = w.pid;
            hwnd = w.hwnd;
            return true;
        }
    }
    return false;
}

int run_loader(int argc, wchar_t** argv) {
    SetConsoleOutputCP(CP_UTF8);
    chromasub::ensure_default_config(chromasub::config_path());

    std::wstring dll = default_dll_path();
    std::string mode;
    DWORD pidArg = 0;
    std::wstring launchPath;

    for (int i = 1; i < argc; ++i) {
        std::wstring a = argv[i];
        if (a == L"--attach") mode = "attach";
        else if (a == L"--detach") mode = "detach";
        else if (a == L"--reload") mode = "reload";
        else if (a == L"--pid" && i + 1 < argc) {
            mode = mode.empty() ? "attach" : mode;
            pidArg = (DWORD)wcstoul(argv[++i], nullptr, 10);
        } else if (a == L"--launch" && i + 1 < argc) {
            mode = "launch";
            launchPath = argv[++i];
        } else if (a == L"--dll" && i + 1 < argc) {
            dll = argv[++i];
        } else if (a == L"--help" || a == L"-h") {
            usage();
            return 0;
        }
    }
    if (mode.empty()) {
        usage();
        return 1;
    }

    DWORD pid = 0;
    HWND hwnd = nullptr;

    if (mode == "launch") {
        println("正在启动: " + wide_to_utf8(launchPath));
        pid = pid_from_launch(launchPath);
        if (!pid) return 2;
        println("等待 TVPMainWindow / 插件就绪...");
        wait_until_ready(pid, 30000);
        hwnd = find_window_for_pid(pid);
        if (!hwnd) {
            auto wins = find_krkr_windows();
            if (!wins.empty()) {
                pid = wins[0].pid;
                hwnd = wins[0].hwnd;
            }
        }
        if (!hwnd) {
            println("未找到 TVPMainWindow");
            return 3;
        }
        mode = "attach";
    }

    if (mode == "attach") {
        if (!pick_target(pidArg ? pidArg : pid, pid, hwnd)) {
            println("未发现正在运行的 32 位 Kirikiri 窗口 (TVPMainWindow)");
            return 3;
        }
        println("目标 PID=" + std::to_string(pid));
        if (!module_loaded(pid, CHROMASUB_DLL_NAME)) {
            if (GetFileAttributesW(dll.c_str()) == INVALID_FILE_ATTRIBUTES) {
                println("找不到 chromasub_krkr.dll: " + wide_to_utf8(dll));
                return 4;
            }
            if (!inject_dll(pid, dll)) return 5;
            println("已注入 chromasub_krkr.dll");
        } else {
            println("插件已在进程中，发送初始化/重载");
        }
        wait_for_ping(pid, 40);
        hwnd = find_window_for_pid(pid);
        if (hwnd) {
            // INIT installs once; a second INIT/RELOAD is a no-op reload of config.
            send_msg(hwnd, WM_CHROMASUB_INIT);
            send_msg(hwnd, WM_CHROMASUB_RELOAD);
        }
        println("附加完成。可用 --reload / --detach。");
        return 0;
    }

    if (!pick_target(pidArg, pid, hwnd)) {
        println("未发现 TVPMainWindow");
        return 3;
    }

    if (mode == "reload") {
        if (!module_loaded(pid, CHROMASUB_DLL_NAME)) {
            println("插件未附加，请先 --attach");
            return 7;
        }
        LRESULT ping = send_msg(hwnd, WM_CHROMASUB_PING);
        if (ping != (LRESULT)CHROMASUB_PING_MAGIC) {
            send_msg(hwnd, WM_CHROMASUB_INIT);
            wait_for_ping(pid, 20);
            hwnd = find_window_for_pid(pid);
        }
        LRESULT r = send_msg(hwnd, WM_CHROMASUB_RELOAD);
        println(r ? "已热重载 config.json" : "重载消息已发送（若插件未附加请先 --attach）");
        return 0;
    }

    if (mode == "detach") {
        if (!module_loaded(pid, CHROMASUB_DLL_NAME)) {
            println("插件未附加，无需卸载");
            return 0;
        }
        send_msg(hwnd, WM_CHROMASUB_UNLOAD);
        wait_for_unready(pid, 40);
        Sleep(50);
        if (!free_dll(pid)) {
            println("FreeLibrary 失败，窗口过程应已恢复");
            return 6;
        }
        println("已卸载 ChromaSub 插件并恢复原窗口过程");
        return 0;
    }

    usage();
    return 1;
}

}  // namespace

int wmain(int argc, wchar_t** argv) {
    try {
        return run_loader(argc, argv);
    } catch (...) {
        println("loader: unexpected C++ exception");
        return 10;
    }
}
