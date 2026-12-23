// Jarvis.exe: starts the bundled Python with Jarvis's code. Opened without words, it shows the window.
#include <windows.h>
#include <wchar.h>

int WINAPI wWinMain(HINSTANCE self, HINSTANCE none, PWSTR words, int show) {
    static wchar_t here[4096], line[33000];
    DWORD size = GetModuleFileNameW(NULL, here, 4096);
    if (!size || size >= 4096) return 1;
    *wcsrchr(here, L'\\') = 0;
    int length = swprintf(line, 33000, L"\"%ls\\python\\pythonw.exe\" -X utf8 -I \"%ls\\code\\jarvis-boot.py\" %ls", here, here, *words ? words : L"app");
    STARTUPINFOW start = {.cb = sizeof start};
    PROCESS_INFORMATION started;
    if (length < 0 || !CreateProcessW(NULL, line, NULL, NULL, FALSE, 0, NULL, NULL, &start, &started)) {
        MessageBoxW(NULL, L"Some of Jarvis's files are missing. Please install him again.", L"Jarvis", MB_ICONERROR);
        return 1;
    }
    return 0;
}
