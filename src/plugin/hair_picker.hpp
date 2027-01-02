#include <commdlg.h>
#include <dlgs.h>
#include <colordlg.h>

// Keep manual corrections separate from config.json and scoped to this game.
static std::string hair_path() {
    wchar_t exe[32768];
    DWORD n = GetModuleFileNameW(nullptr, exe, 32768);
    uint64_t hash = 14695981039346656037ULL;
    for (DWORD i=0; i<n; ++i) hash = (hash ^ exe[i]) * 1099511628211ULL;
    return chromasub::user_data_dir() + "\\hair-" + std::to_string(hash) + ".txt";
}

static std::string edit_path() {
    return hair_path() + "." + std::to_string(GetCurrentProcessId()) + ".tmp";
}

struct HairPicker {
    std::wstring title;
    bool reset = false;
    bool sampling = false;
    HWND game = nullptr;
};

static constexpr int kEyedropper = 0x4310;

static void add_eyedropper(HWND dlg) {
    // CC_FULLOPEN leaves the expand button disabled. Reuse its rectangle
    // and font rather than assuming any particular dialog language or DPI.
    HWND expand = GetDlgItem(dlg, COLOR_MIX);
    RECT r{};
    if (!expand || !GetWindowRect(expand, &r)) return;
    MapWindowPoints(nullptr, dlg, reinterpret_cast<POINT*>(&r), 2);
    HWND button = CreateWindowExW(0, L"BUTTON", L"吸管取色 · 点击游戏画面",
        WS_CHILD | WS_TABSTOP | BS_PUSHBUTTON, r.left, r.top, r.right-r.left, r.bottom-r.top,
        dlg, reinterpret_cast<HMENU>(kEyedropper), g_hinst, nullptr);
    if (!button) return;
    SendMessageW(button, WM_SETFONT, SendMessageW(expand, WM_GETFONT, 0, 0), FALSE);
    ShowWindow(expand, SW_HIDE);
    ShowWindow(button, SW_SHOW);
}

static void stop_sampling(HWND dlg, HairPicker* state) {
    state->sampling = false;
    if (GetCapture() == dlg) ReleaseCapture();
    SetWindowRgn(dlg, nullptr, TRUE);
    SetCursor(LoadCursorW(nullptr, MAKEINTRESOURCEW(32512)));
}

static COLORREF game_pixel(HWND game) {
    POINT pt{};
    RECT client{};
    if (!GetCursorPos(&pt) || !ScreenToClient(game, &pt) ||
        !GetClientRect(game, &client) || !PtInRect(&client, pt)) return CLR_INVALID;
    HDC dc = GetDC(game);
    if (!dc) return CLR_INVALID;
    COLORREF pixel = GetPixel(dc, pt.x, pt.y);
    ReleaseDC(game, dc);
    return pixel;
}

static UINT_PTR CALLBACK hair_hook(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_INITDIALOG) {
        auto state = reinterpret_cast<HairPicker*>(reinterpret_cast<CHOOSECOLORW*>(lp)->lCustData);
        SetWindowLongPtrW(dlg, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(state));
        SetWindowTextW(dlg, state->title.c_str());
        SetDlgItemTextW(dlg, pshHelp, L"恢复默认");
        add_eyedropper(dlg);
        return FALSE;
    }
    auto state = reinterpret_cast<HairPicker*>(GetWindowLongPtrW(dlg, GWLP_USERDATA));
    if (!state) return FALSE;
    if (state->sampling) {
        if (msg == WM_MOUSEMOVE || msg == WM_SETCURSOR) {
            SetCursor(LoadCursorW(nullptr, MAKEINTRESOURCEW(32515)));
            return TRUE;
        }
        if (msg == WM_LBUTTONDOWN || msg == WM_RBUTTONDOWN) return TRUE;
        if (msg == WM_LBUTTONUP) {
            COLORREF pixel = game_pixel(state->game);
            if (pixel == CLR_INVALID) return TRUE;
            stop_sampling(dlg, state);
            SendMessageW(dlg, RegisterWindowMessageW(SETRGBSTRINGW), 0, pixel);
            return TRUE;
        }
        if (msg == WM_RBUTTONUP || msg == WM_CANCELMODE || msg == WM_CAPTURECHANGED ||
            msg == WM_CLOSE || (msg == WM_ACTIVATE && LOWORD(wp) == WA_INACTIVE) ||
            (msg == WM_COMMAND && (LOWORD(wp) == IDCANCEL || LOWORD(wp) == IDOK))) {
            stop_sampling(dlg, state);
            return TRUE;
        }
    }
    if (msg == WM_COMMAND && LOWORD(wp) == kEyedropper) {
        // Keep the modal dialog active for Escape and capture the click so
        // the game cannot interpret it as advancing the current sentence.
        SetCapture(dlg);
        if (GetCapture() != dlg) return TRUE;
        HRGN empty = CreateRectRgn(0,0,0,0);
        if (!empty || !SetWindowRgn(dlg, empty, TRUE)) {
            if (empty) DeleteObject(empty);
            ReleaseCapture();
            return TRUE;
        }
        state->sampling = true;
        SetCursor(LoadCursorW(nullptr, MAKEINTRESOURCEW(32515)));
        return TRUE;
    }
    if (msg == WM_COMMAND && LOWORD(wp) == pshHelp) {
        state->reset = true;
        EndDialog(dlg, IDCANCEL);
        return TRUE;
    }
    return FALSE;
}

static bool editingHair = false;

static void edit_hair(HWND owner) {
    struct Guard {
        Guard() { editingHair=true; }
        ~Guard() { editingHair=false; }
    } guard;
    const auto tmp = utf8_to_wide(edit_path());
    auto alert = [owner](const wchar_t* msg) {
        MessageBoxW(owner,msg,L"ChromaSub · 角色发色",MB_OK|MB_ICONINFORMATION);
    };
    DeleteFileW(tmp.c_str());
    // The TJS receipt carries the color and speaker name as UTF-16 text.
    // Only a decimal RGB number ever passes back into the script.
    wchar_t data[512] = {};
    if (exec_tjs_utf8("global.csBeginHairEdit();")) {
        FILE* f = _wfopen(tmp.c_str(),L"rb");
        if (f) {
            fread(data,sizeof(wchar_t),511,f);
            fclose(f);
        }
    }
    DeleteFileW(tmp.c_str());
    wchar_t* row = data + (data[0]==0xfeff);
    row[wcscspn(row,L"\r\n")] = 0;
    if (wcslen(row)<=7 || row[0]!=L'#') {
        alert(L"请开启字幕美化，并在有角色说话时按 Alt + F9。");
        return;
    }
    std::wstring hex(row,7);
    unsigned rgb = wcstoul(hex.c_str()+1,nullptr,16);
    HairPicker state{L"ChromaSub · " + std::wstring(row+7) + L" · 发色 " + hex};
    state.game = owner;
    static COLORREF custom[16] = {};
    CHOOSECOLORW cc{};
    cc.lStructSize=sizeof(cc);
    cc.hwndOwner=owner;
    cc.rgbResult=RGB(rgb>>16,(rgb>>8)&255,rgb&255);
    cc.lpCustColors=custom;
    cc.Flags=CC_FULLOPEN|CC_RGBINIT|CC_ENABLEHOOK|CC_SHOWHELP;
    cc.lpfnHook=hair_hook;
    cc.lCustData=reinterpret_cast<LPARAM>(&state);
    if (!ChooseColorW(&cc) && !state.reset) {
        if (CommDlgExtendedError()) alert(L"无法打开系统调色板。");
        return;
    }
    int value = state.reset ? -1 : (GetRValue(cc.rgbResult)<<16) |
        (GetGValue(cc.rgbResult)<<8) | GetBValue(cc.rgbResult);
    if (!exec_tjs_utf8("global.csStageHairEdit("+std::to_string(value)+");") ||
        !MoveFileExW(tmp.c_str(),utf8_to_wide(hair_path()).c_str(),
                     MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH)) {
        DeleteFileW(tmp.c_str());
        alert(L"无法保存角色发色，请检查 ChromaSub 数据目录。");
        return;
    }
    exec_tjs_utf8("global.csFinishHairEdit();");
}
