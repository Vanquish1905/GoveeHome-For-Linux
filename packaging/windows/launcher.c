/* GoveeHome.exe / goveehome-cli.exe
 *
 * Small starter for the Windows build. It sets up the folders of the
 * bundled GTK and Python next to the exe and then runs
 * "python -m goveehome" inside this process, so the task manager and
 * the firewall see GoveeHome.exe and not python.exe.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>
#include <stdlib.h>
#include <wchar.h>

#ifndef PYTHON_DLL
#define PYTHON_DLL L"libpython3.14.dll"
#endif

typedef int (*py_main_t)(int, wchar_t **);

static wchar_t root[MAX_PATH];

static void set_path(const wchar_t *name, const wchar_t *sub)
{
    wchar_t value[MAX_PATH * 2];
    _snwprintf(value, MAX_PATH * 2, L"%ls\\%ls", root, sub);
    value[MAX_PATH * 2 - 1] = 0;
    SetEnvironmentVariableW(name, value);
}

static void fail(const wchar_t *what)
{
    wchar_t text[MAX_PATH * 2];
    _snwprintf(text, MAX_PATH * 2, L"GoveeHome could not start:\n%ls\n\nPlease reinstall GoveeHome.", what);
    text[MAX_PATH * 2 - 1] = 0;
    MessageBoxW(NULL, text, L"GoveeHome", MB_ICONERROR | MB_OK);
}

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE prev, PWSTR cmd, int show)
{
    wchar_t exe[MAX_PATH];
    (void)inst; (void)prev; (void)cmd; (void)show;

    if (!GetModuleFileNameW(NULL, exe, MAX_PATH))
        return 1;
    wcscpy(root, exe);
    wchar_t *slash = wcsrchr(root, L'\\');
    if (slash)
        *slash = 0;

    /* Where everything lives. */
    wchar_t bin[MAX_PATH], path[32768], old[32000];
    _snwprintf(bin, MAX_PATH, L"%ls\\bin", root);
    bin[MAX_PATH - 1] = 0;
    DWORD n = GetEnvironmentVariableW(L"PATH", old, 32000);
    if (n == 0 || n >= 32000)
        old[0] = 0;
    _snwprintf(path, 32768, L"%ls;%ls", bin, old);
    path[32767] = 0;
    SetEnvironmentVariableW(L"PATH", path);
    SetDllDirectoryW(bin);

    SetEnvironmentVariableW(L"PYTHONHOME", root);
    set_path(L"PYTHONPATH", L"app");
    SetEnvironmentVariableW(L"PYTHONNOUSERSITE", L"1");
    SetEnvironmentVariableW(L"PYTHONUTF8", L"1");
    set_path(L"XDG_DATA_DIRS", L"share");
    set_path(L"GSETTINGS_SCHEMA_DIR", L"share\\glib-2.0\\schemas");
    set_path(L"GI_TYPELIB_PATH", L"lib\\girepository-1.0");
    set_path(L"GDK_PIXBUF_MODULE_FILE", L"lib\\gdk-pixbuf-2.0\\2.10.0\\loaders.cache");
    set_path(L"GOVEEHOME_BUNDLE_ROOT", L".");
    SetEnvironmentVariableW(L"GOVEEHOME_BUNDLE", exe);

    wchar_t dll[MAX_PATH];
    _snwprintf(dll, MAX_PATH, L"%ls\\%ls", bin, PYTHON_DLL);
    dll[MAX_PATH - 1] = 0;
    HMODULE py = LoadLibraryExW(dll, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    if (!py) {
        fail(dll);
        return 1;
    }
    py_main_t py_main = (py_main_t)(void *)GetProcAddress(py, "Py_Main");
    if (!py_main) {
        fail(L"Py_Main is missing in the Python library");
        return 1;
    }

    int argc = 0;
    wchar_t **argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!argv)
        return 1;
    wchar_t **args = calloc((size_t)argc + 4, sizeof(wchar_t *));
    if (!args)
        return 1;
    int k = 0;
    args[k++] = exe;
    args[k++] = L"-m";
    args[k++] = L"goveehome";
    for (int i = 1; i < argc; i++)
        args[k++] = argv[i];
    args[k] = NULL;
    return py_main(k, args);
}

/* The console build (goveehome-cli.exe) starts here. */
int wmain(void)
{
    return wWinMain(GetModuleHandleW(NULL), NULL, NULL, SW_SHOWDEFAULT);
}
