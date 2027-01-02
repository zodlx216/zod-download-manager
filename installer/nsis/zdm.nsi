; ZOD Download Manager 3.0 (Polyglot Ultimate Edition) — NSIS Windows Installer
; Compiles natively on Linux (makensis) or Windows into ZDM-Setup-3.0.0.exe

Unicode true
!include "MUI2.nsh"

!define APP_NAME "ZOD Download Manager"
!define APP_VERSION "3.0.0"
!define APP_PUBLISHER "ZOD Software"
!define APP_EXE "ZDM.exe"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\ZODDownloadManager"

Name "${APP_NAME} ${APP_VERSION}"
OutFile "../../dist/installer/ZDM-Setup-${APP_VERSION}.exe"
InstallDir "$LOCALAPPDATA\${APP_NAME}"
InstallDirRegKey HKCU "${UNINST_KEY}" "InstallLocation"
RequestExecutionLevel user
SetCompressor /SOLID lzma

!define MUI_ICON "../../assets/zdm.ico"
!define MUI_UNICON "../../assets/zdm.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_LANGUAGE "Arabic"

!macro StopZdmProcesses
  nsExec::ExecToLog `"$SYSDIR\taskkill.exe" /IM ZDM.exe /F`
  nsExec::ExecToLog `"$SYSDIR\taskkill.exe" /IM zdm-desktop.exe /F`
  nsExec::ExecToLog `"$SYSDIR\taskkill.exe" /IM zdm-core.exe /F`
  nsExec::ExecToLog `"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -Command "Get-CimInstance Win32_Process | Where-Object { $$_.ExecutablePath -like '*$INSTDIR*' -or $$_.CommandLine -like '*backend-python*server.py*' } | ForEach-Object { Stop-Process -Id $$_.ProcessId -Force -ErrorAction SilentlyContinue }"`
  Sleep 800
!macroend

Function .onInit
  !insertmacro MUI_LANGDLL_DISPLAY
  !insertmacro StopZdmProcesses
FunctionEnd

Section "ZOD Download Manager (Core)" SecMain
  SectionIn RO
  SetOutPath "$INSTDIR"
  File "../../dist/windows/ZDM.exe"
  File "../../README.md"

  SetOutPath "$INSTDIR\bin"
  File "../../dist/windows/bin/zdm-core.exe"
  File "../../dist/windows/bin/zdm-desktop.exe"
  File "../../dist/windows/bin/WebView2Loader.dll"

  SetOutPath "$INSTDIR\python-embed"
  File /r "../../dist/windows/python-embed/*.*"

  SetOutPath "$INSTDIR\backend-python"
  File /r "../../dist/windows/backend-python/*.*"

  SetOutPath "$INSTDIR\frontend-web"
  File /r "../../dist/windows/frontend-web/*.*"

  SetOutPath "$INSTDIR\plugins"
  File /r "../../dist/windows/plugins/*.*"

  SetOutPath "$INSTDIR\extensions"
  File /r "../../dist/windows/extensions/*.*"

  SetOutPath "$INSTDIR\extension-js"
  File /r "../../dist/windows/extension-js/*.*"

  SetOutPath "$INSTDIR\native-messaging"
  File /r "../../dist/windows/native-messaging/*.*"

  SetOutPath "$INSTDIR\assets"
  File /r "../../dist/windows/assets/*.*"

  ; Start Menu & Desktop shortcuts
  CreateDirectory "$SMPROGRAMS\${APP_NAME}"
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\assets\zdm.ico"
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\Uninstall ${APP_NAME}.lnk" "$INSTDIR\Uninstall.exe"
  CreateShortcut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\assets\zdm.ico"

  ; Register Chrome, Edge & Firefox Native Messaging Host
  WriteRegStr HKCU "Software\Google\Chrome\NativeMessagingHosts\com.zod.zdm" "" "$INSTDIR\native-messaging\com.zod.zdm.json"
  WriteRegStr HKCU "Software\Microsoft\Edge\NativeMessagingHosts\com.zod.zdm" "" "$INSTDIR\native-messaging\com.zod.zdm.json"
  WriteRegStr HKCU "Software\Mozilla\NativeMessagingHosts\com.zod.zdm" "" "$INSTDIR\native-messaging\com.zod.zdm.firefox.json"

  ; Write Uninstaller & Add/Remove Programs metadata
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\assets\zdm.ico"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd

Section "Uninstall"
  !insertmacro StopZdmProcesses

  Delete "$DESKTOP\${APP_NAME}.lnk"
  RMDir /r "$SMPROGRAMS\${APP_NAME}"
  DeleteRegKey HKCU "Software\Google\Chrome\NativeMessagingHosts\com.zod.zdm"
  DeleteRegKey HKCU "Software\Microsoft\Edge\NativeMessagingHosts\com.zod.zdm"
  DeleteRegKey HKCU "Software\Mozilla\NativeMessagingHosts\com.zod.zdm"
  DeleteRegKey HKCU "${UNINST_KEY}"
  RMDir /r "$INSTDIR"
SectionEnd
