/*
 * ZOD Download Manager 3.0 — Native Windows Standalone Desktop GUI Window
 * Pure Win32 + Windows 10/11 Dark Titlebar + Microsoft Edge WebView2
 * (Dynamically loads WebView2Loader.dll — cross-compiles cleanly with MinGW-w64!)
 *
 * Exit code 2 signals that WebView2 Runtime / WebView2Loader.dll is unavailable
 * so backend-python/server.py can seamlessly fall back to browser --app mode.
 */

#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#define WIN32_LEAN_AND_MEAN

#include <windows.h>
#include <shlobj.h>
#include <shellapi.h>
#include <objbase.h>
#include <dwmapi.h>
#include <stdio.h>
#include <stdlib.h>
#include <string>

#include "WebView2.h"

static const wchar_t *kWindowClass = L"ZdmNativeDesktopWindow";
static const wchar_t *kWindowTitle = L"ZOD Download Manager";
static const UINT kCopyDataNavigate = 0x5A444D01;

static HWND g_hwnd = nullptr;
static ICoreWebView2Controller *g_controller = nullptr;
static ICoreWebView2 *g_webview = nullptr;
static std::wstring g_initial_url;
static bool g_webview_ready = false;

typedef HRESULT(STDAPICALLTYPE *CreateWebView2EnvFn)(
    PCWSTR browserExecutableFolder,
    PCWSTR userDataFolder,
    ICoreWebView2EnvironmentOptions *environmentOptions,
    ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler *environmentCreatedHandler);

static void enable_dark_titlebar(HWND hwnd) {
    HMODULE dwm = LoadLibraryW(L"dwmapi.dll");
    if (!dwm) return;
    typedef HRESULT(WINAPI *DwmSetAttrFn)(HWND, DWORD, LPCVOID, DWORD);
    auto fn = reinterpret_cast<DwmSetAttrFn>(
        reinterpret_cast<void *>(GetProcAddress(dwm, "DwmSetWindowAttribute")));
    if (fn) {
        BOOL dark = TRUE;
        /* DWMWA_USE_IMMERSIVE_DARK_MODE = 20 (Win11 / Win10 20H1+), fallback 19 (older Win10) */
        if (FAILED(fn(hwnd, 20, &dark, sizeof(dark)))) {
            fn(hwnd, 19, &dark, sizeof(dark));
        }
    }
    FreeLibrary(dwm);
}

static void resize_webview(HWND hwnd) {
    if (!g_controller) return;
    RECT bounds;
    GetClientRect(hwnd, &bounds);
    g_controller->put_Bounds(bounds);
}

/* Minimal COM handler for CreateCoreWebView2ControllerCompleted */
class ControllerCompletedHandler final : public ICoreWebView2CreateCoreWebView2ControllerCompletedHandler {
    ULONG ref_ = 1;
public:
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void **ppv) override {
        if (!ppv) return E_POINTER;
        if (riid == IID_IUnknown || riid == IID_ICoreWebView2CreateCoreWebView2ControllerCompletedHandler) {
            *ppv = static_cast<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler *>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return InterlockedIncrement(&ref_); }
    ULONG STDMETHODCALLTYPE Release() override {
        ULONG r = InterlockedDecrement(&ref_);
        if (r == 0) delete this;
        return r;
    }
    HRESULT STDMETHODCALLTYPE Invoke(HRESULT result, ICoreWebView2Controller *controller) override {
        if (FAILED(result) || !controller) {
            PostQuitMessage(2);
            return S_OK;
        }
        g_controller = controller;
        g_controller->AddRef();
        g_controller->get_CoreWebView2(&g_webview);
        g_webview_ready = true;

        if (g_webview) {
            ICoreWebView2Settings *settings = nullptr;
            if (SUCCEEDED(g_webview->get_Settings(&settings)) && settings) {
                settings->put_IsScriptEnabled(TRUE);
                settings->put_IsWebMessageEnabled(TRUE);
                settings->put_IsStatusBarEnabled(FALSE);
                wchar_t dev_buf[8] = {0};
                bool dev_mode = (GetEnvironmentVariableW(L"ZDM_DEVTOOLS", dev_buf, 8) > 0 && wcscmp(dev_buf, L"1") == 0);
                settings->put_AreDevToolsEnabled(dev_mode ? TRUE : FALSE);
                settings->put_AreDefaultContextMenusEnabled(dev_mode ? TRUE : FALSE);
                settings->Release();
            }
            g_webview->Navigate(g_initial_url.c_str());
        }

        resize_webview(g_hwnd);
        g_controller->put_IsVisible(TRUE);
        return S_OK;
    }
};

/* Minimal COM handler for CreateCoreWebView2EnvironmentCompleted */
class EnvCompletedHandler final : public ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler {
    ULONG ref_ = 1;
public:
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void **ppv) override {
        if (!ppv) return E_POINTER;
        if (riid == IID_IUnknown || riid == IID_ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler) {
            *ppv = static_cast<ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler *>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return InterlockedIncrement(&ref_); }
    ULONG STDMETHODCALLTYPE Release() override {
        ULONG r = InterlockedDecrement(&ref_);
        if (r == 0) delete this;
        return r;
    }
    HRESULT STDMETHODCALLTYPE Invoke(HRESULT result, ICoreWebView2Environment *env) override {
        if (FAILED(result) || !env) {
            PostQuitMessage(2);
            return S_OK;
        }
        auto *ctrl_handler = new ControllerCompletedHandler();
        HRESULT hr = env->CreateCoreWebView2Controller(g_hwnd, ctrl_handler);
        ctrl_handler->Release();
        if (FAILED(hr)) {
            PostQuitMessage(2);
        }
        return S_OK;
    }
};

static LRESULT CALLBACK wnd_proc(HWND hwnd, UINT msg, WPARAM wParam, LPARAM lParam) {
    switch (msg) {
        case WM_SIZE:
            resize_webview(hwnd);
            return 0;
        case WM_GETMINMAXINFO: {
            auto *mmi = reinterpret_cast<MINMAXINFO *>(lParam);
            mmi->ptMinTrackSize.x = 860;
            mmi->ptMinTrackSize.y = 560;
            return 0;
        }
        case WM_COPYDATA: {
            auto *cds = reinterpret_cast<COPYDATASTRUCT *>(lParam);
            if (cds && cds->dwData == kCopyDataNavigate && cds->lpData && cds->cbData >= sizeof(wchar_t)) {
                std::wstring new_url(reinterpret_cast<const wchar_t *>(cds->lpData), cds->cbData / sizeof(wchar_t));
                while (!new_url.empty() && new_url.back() == L'\0') new_url.pop_back();
                if (new_url.rfind(L"http://127.0.0.1:", 0) == 0 && g_webview) {
                    g_webview->Navigate(new_url.c_str());
                }
            }
            if (IsIconic(hwnd)) ShowWindow(hwnd, SW_RESTORE);
            SetForegroundWindow(hwnd);
            return TRUE;
        }
        case WM_DESTROY:
            if (g_webview) { g_webview->Release(); g_webview = nullptr; }
            if (g_controller) { g_controller->Close(); g_controller->Release(); g_controller = nullptr; }
            PostQuitMessage(0);
            return 0;
        default:
            return DefWindowProcW(hwnd, msg, wParam, lParam);
    }
}

static std::wstring get_exe_dir() {
    wchar_t buf[MAX_PATH] = {0};
    GetModuleFileNameW(nullptr, buf, MAX_PATH);
    std::wstring path(buf);
    size_t pos = path.find_last_of(L"\\/");
    return pos == std::wstring::npos ? L"." : path.substr(0, pos);
}

static std::wstring get_webview_data_dir() {
    wchar_t local_app[MAX_PATH] = {0};
    if (GetEnvironmentVariableW(L"LOCALAPPDATA", local_app, MAX_PATH) > 0) {
        return std::wstring(local_app) + L"\\ZDM\\webview2";
    }
    return get_exe_dir() + L"\\webview2";
}

int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE, PWSTR, int nShow) {
    int argc = 0;
    LPWSTR *argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!argv || argc < 2) {
        if (argv) LocalFree(argv);
        return 2;
    }
    g_initial_url = argv[1];
    LocalFree(argv);

    if (g_initial_url.rfind(L"http://127.0.0.1:", 0) != 0) {
        return 2;
    }

    /* If a ZDM native window is already open, focus it and update URL */
    HWND existing = FindWindowW(kWindowClass, nullptr);
    if (existing) {
        COPYDATASTRUCT cds;
        cds.dwData = kCopyDataNavigate;
        cds.cbData = static_cast<DWORD>((g_initial_url.size() + 1) * sizeof(wchar_t));
        cds.lpData = const_cast<wchar_t *>(g_initial_url.c_str());
        SendMessageW(existing, WM_COPYDATA, 0, reinterpret_cast<LPARAM>(&cds));
        return 0;
    }

    /* Load bundled WebView2Loader.dll next to zdm-desktop.exe (or system PATH) */
    std::wstring loader_path = get_exe_dir() + L"\\WebView2Loader.dll";
    HMODULE loader = LoadLibraryW(loader_path.c_str());
    if (!loader) loader = LoadLibraryW(L"WebView2Loader.dll");
    if (!loader) {
        return 2;
    }
    auto create_env = reinterpret_cast<CreateWebView2EnvFn>(
        reinterpret_cast<void *>(GetProcAddress(loader, "CreateCoreWebView2EnvironmentWithOptions")));
    if (!create_env) {
        FreeLibrary(loader);
        return 2;
    }

    SetProcessDPIAware();
    CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);

    HBRUSH bg_brush = CreateSolidBrush(RGB(16, 0, 32));
    WNDCLASSEXW wc = {};
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = wnd_proc;
    wc.hInstance = hInst;
    wc.hIcon = LoadIconW(hInst, MAKEINTRESOURCEW(1));
    wc.hIconSm = LoadIconW(hInst, MAKEINTRESOURCEW(1));
    wc.hCursor = LoadCursorW(nullptr, IDC_ARROW);
    wc.hbrBackground = bg_brush;
    wc.lpszClassName = kWindowClass;

    if (!RegisterClassExW(&wc)) {
        CoUninitialize();
        FreeLibrary(loader);
        return 2;
    }

    int w = 1240, h = 800;
    int sx = GetSystemMetrics(SM_CXSCREEN);
    int sy = GetSystemMetrics(SM_CYSCREEN);
    int x = (sx > w) ? (sx - w) / 2 : CW_USEDEFAULT;
    int y = (sy > h) ? (sy - h) / 2 : CW_USEDEFAULT;

    g_hwnd = CreateWindowExW(
        0, kWindowClass, kWindowTitle, WS_OVERLAPPEDWINDOW,
        x, y, w, h, nullptr, nullptr, hInst, nullptr);
    if (!g_hwnd) {
        CoUninitialize();
        FreeLibrary(loader);
        return 2;
    }

    enable_dark_titlebar(g_hwnd);
    ShowWindow(g_hwnd, nShow ? nShow : SW_SHOW);
    UpdateWindow(g_hwnd);

    std::wstring user_data = get_webview_data_dir();
    auto *env_handler = new EnvCompletedHandler();
    HRESULT hr = create_env(nullptr, user_data.c_str(), nullptr, env_handler);
    env_handler->Release();
    if (FAILED(hr)) {
        DestroyWindow(g_hwnd);
        CoUninitialize();
        FreeLibrary(loader);
        return 2;
    }

    MSG msg;
    while (GetMessageW(&msg, nullptr, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }

    int exit_code = static_cast<int>(msg.wParam);
    DeleteObject(bg_brush);
    CoUninitialize();
    FreeLibrary(loader);
    return exit_code;
}
