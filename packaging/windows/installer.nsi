; GoveeHome installer, built by packaging/windows/build.py
;
;   makensis -DVERSION=1.8.9 -DSTAGE=<folder> -DOUTFILE=<setup.exe> -DICON=<ico> installer.nsi
;
; Silent install: GoveeHome-Setup.exe /S
; /LAUNCH starts GoveeHome when the install is finished (used by the updater).

Unicode true
SetCompressor /SOLID lzma
RequestExecutionLevel admin
ManifestDPIAware true

!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "x64.nsh"

!define APP "GoveeHome"
!define PUBLISHER "vanquish1905"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\GoveeHome"
!define URL "https://github.com/Vanquish1905/GoveeHome-For-Linux"

Name "${APP} ${VERSION}"
OutFile "${OUTFILE}"
InstallDir "$PROGRAMFILES64\${APP}"
InstallDirRegKey HKLM "${UNINST_KEY}" "InstallLocation"
BrandingText "${APP} ${VERSION}"

VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "${APP}"
VIAddVersionKey "CompanyName" "${PUBLISHER}"
VIAddVersionKey "FileDescription" "${APP} installer"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "${PUBLISHER}, EPL-2.0"

!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\GoveeHome.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Start GoveeHome"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${STAGE}\LICENSE.txt"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "GoveeHome needs 64-bit Windows."
    Abort
  ${EndIf}
  SetRegView 64
FunctionEnd

Function un.onInit
  SetRegView 64
FunctionEnd

Section "GoveeHome" Main
  SectionIn RO
  ; Close a running copy so its files can be replaced.
  nsExec::Exec 'taskkill /F /T /IM GoveeHome.exe'
  Sleep 800

  ; The old program files go, the settings in %APPDATA%\GoveeHome stay.
  RMDir /r "$INSTDIR\bin"
  RMDir /r "$INSTDIR\lib"
  RMDir /r "$INSTDIR\share"
  RMDir /r "$INSTDIR\app"

  SetOutPath "$INSTDIR"
  File /r "${STAGE}\*.*"

  ; Image loaders (SVG icons) look up where they are installed.
  nsExec::Exec '"$INSTDIR\bin\gdk-pixbuf-query-loaders.exe" --update-cache'

  ; Light replies arrive on UDP port 4002.
  nsExec::Exec 'netsh advfirewall firewall delete rule name="GoveeHome"'
  nsExec::Exec 'netsh advfirewall firewall add rule name="GoveeHome" dir=in action=allow program="$INSTDIR\GoveeHome.exe" enable=yes profile=private,domain'
  nsExec::Exec 'netsh advfirewall firewall add rule name="GoveeHome" dir=in action=allow protocol=UDP localport=4002 enable=yes profile=private,domain'

  CreateShortcut "$SMPROGRAMS\GoveeHome.lnk" "$INSTDIR\GoveeHome.exe" "" "$INSTDIR\goveehome.ico"

  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKLM "${UNINST_KEY}" "DisplayName" "${APP}"
  WriteRegStr HKLM "${UNINST_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKLM "${UNINST_KEY}" "Publisher" "${PUBLISHER}"
  WriteRegStr HKLM "${UNINST_KEY}" "URLInfoAbout" "${URL}"
  WriteRegStr HKLM "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\goveehome.ico"
  WriteRegStr HKLM "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${UNINST_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKLM "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKLM "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKLM "${UNINST_KEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKLM "${UNINST_KEY}" "EstimatedSize" "$0"

  ; Started by the updater: open the new version straight away.
  ${GetParameters} $R0
  ClearErrors
  ${GetOptions} $R0 "/LAUNCH" $R1
  ${IfNot} ${Errors}
    Exec '"$INSTDIR\GoveeHome.exe"'
  ${EndIf}
SectionEnd

Section "Uninstall"
  nsExec::Exec 'taskkill /F /T /IM GoveeHome.exe'
  Sleep 800
  nsExec::Exec 'netsh advfirewall firewall delete rule name="GoveeHome"'
  ; Remove "start with the computer" for this user.
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "GoveeHome"
  Delete "$SMPROGRAMS\GoveeHome.lnk"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKLM "${UNINST_KEY}"
  ; Your settings and paintings in %APPDATA%\GoveeHome are kept.
SectionEnd
