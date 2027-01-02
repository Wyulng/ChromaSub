#pragma once

// Shared by chromasub_krkr.dll and chromasub_loader.exe.
// Custom messages are delivered to the subclassed TVPMainWindow so every
// TJS2 operation runs on the game's main UI thread.

#ifndef WM_APP
#define WM_APP 0x8000
#endif

// Keep the live-verified probe message id for the initial eval/init path.
static const unsigned WM_CHROMASUB_INIT = WM_APP + 0x353;
static const unsigned WM_CHROMASUB_RELOAD = WM_APP + 0x354;
static const unsigned WM_CHROMASUB_UNLOAD = WM_APP + 0x355;
static const unsigned WM_CHROMASUB_PING = WM_APP + 0x356;

static const unsigned CHROMASUB_PING_MAGIC = 0x43534231u;  // 'CSB1'
static const wchar_t CHROMASUB_WNDCLASS[] = L"TVPMainWindow";
static const wchar_t CHROMASUB_WNDCLASS_KR2[] = L"TTVPWindowForm";
#ifdef _WIN64
static const wchar_t CHROMASUB_DLL_NAME[] = L"chromasub_krkr64.dll";
#else
static const wchar_t CHROMASUB_DLL_NAME[] = L"chromasub_krkr.dll";
#endif

inline bool chromasub_is_main_wndclass(const wchar_t* cls) {
    if (!cls) return false;
    const wchar_t* a = CHROMASUB_WNDCLASS;
    const wchar_t* b = CHROMASUB_WNDCLASS_KR2;
    const wchar_t* p = cls;
    while (*a && *p == *a) {
        ++a;
        ++p;
    }
    if (*a == 0 && *p == 0) return true;
    p = cls;
    while (*b && *p == *b) {
        ++b;
        ++p;
    }
    return *b == 0 && *p == 0;
}
