/*
 * ZOD Download Manager 2.0 — Lightweight Native C Launcher
 * Prefers bundled Python Embeddable (python-embed\pythonw.exe) on Windows so end-users
 * need zero prerequisites, falling back to system Python.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

static int file_exists_w(const wchar_t *path) {
    DWORD attr = GetFileAttributesW(path);
    return (attr != INVALID_FILE_ATTRIBUTES && !(attr & FILE_ATTRIBUTE_DIRECTORY));
}

int WINAPI WinMain(HINSTANCE hInst, HINSTANCE hPrev, LPSTR lpCmdLine, int nShow) {
    (void)hInst;
    (void)hPrev;
    (void)nShow;

    wchar_t exePath[MAX_PATH];
    DWORD len = GetModuleFileNameW(NULL, exePath, MAX_PATH);
    if (len == 0 || len >= MAX_PATH) {
        return 1;
    }
    wchar_t *slash = wcsrchr(exePath, L'\\');
    if (slash) {
        *slash = L'\0';
    }

    wchar_t embeddedPy[MAX_PATH];
    _snwprintf(embeddedPy, MAX_PATH, L"%s\\python-embed\\pythonw.exe", exePath);
    const wchar_t *pyExe = file_exists_w(embeddedPy) ? embeddedPy : L"pythonw.exe";

    wchar_t cmd[2048];
    if (lpCmdLine && lpCmdLine[0] != '\0') {
        wchar_t extra[512];
        MultiByteToWideChar(CP_UTF8, 0, lpCmdLine, -1, extra, 512);
        _snwprintf(cmd, 2048, L"\"%s\" \"%s\\backend-python\\server.py\" %s", pyExe, exePath, extra);
    } else {
        _snwprintf(cmd, 2048, L"\"%s\" \"%s\\backend-python\\server.py\"", pyExe, exePath);
    }

    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof(si));
    ZeroMemory(&pi, sizeof(pi));
    si.cb = sizeof(si);

    if (!CreateProcessW(NULL, cmd, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, exePath, &si, &pi)) {
        MessageBoxW(NULL, L"Could not launch ZOD Download Manager. Ensure Python 3 or bundled runtime is present.",
                    L"ZOD Download Manager", MB_ICONERROR | MB_OK);
        return 1;
    }
    CloseHandle(pi.hProcess);
    CloseHandle(pi.hThread);
    return 0;
}

#else
#include <libgen.h>
#include <limits.h>
#include <unistd.h>

int main(int argc, char **argv) {
    char exe_buf[PATH_MAX];
    char resolved[PATH_MAX];
    ssize_t n = readlink("/proc/self/exe", resolved, sizeof(resolved) - 1);
    if (n > 0) {
        resolved[n] = '\0';
    } else if (!realpath(argv[0], resolved)) {
        snprintf(resolved, sizeof(resolved), ".");
    }
    strncpy(exe_buf, resolved, sizeof(exe_buf) - 1);
    exe_buf[sizeof(exe_buf) - 1] = '\0';
    char *dir = dirname(exe_buf);

    char server_path[PATH_MAX];
    snprintf(server_path, sizeof(server_path), "%s/../backend-python/server.py", dir);

    char **new_argv = calloc((size_t)(argc + 3), sizeof(char *));
    if (!new_argv) {
        perror("calloc");
        return 1;
    }
    new_argv[0] = "python3";
    new_argv[1] = server_path;
    for (int i = 1; i < argc; i++) {
        new_argv[i + 1] = argv[i];
    }
    new_argv[argc + 1] = NULL;

    execvp("python3", new_argv);
    perror("failed to execute python3");
    free(new_argv);
    return 1;
}
#endif
