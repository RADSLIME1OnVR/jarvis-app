; Installs Jarvis for the current user only, so Windows doesn't ask for an administrator.
Target amd64-unicode
SetCompressor /SOLID lzma
!include MUI2.nsh
!include LogicLib.nsh
Name "Jarvis"
OutFile "${OUT}"
InstallDir "$LOCALAPPDATA\Programs\Jarvis"
RequestExecutionLevel user
!define UNINSTALL "Software\Microsoft\Windows\CurrentVersion\Uninstall\Jarvis"
!define MUI_ICON "${FILES}\jarvis.ico"
!define MUI_UNICON "${FILES}\jarvis.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\Jarvis.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Open Jarvis"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "Jarvis"
VIAddVersionKey "FileDescription" "Jarvis installer"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "Comments" "https://github.com/RADSLIME1OnVR/jarvis-app"
VIAddVersionKey "LegalCopyright" ""

; Ask a listening Jarvis to close, and wait until his files are free.
!macro CloseJarvis
  System::Call 'kernel32::OpenEventW(i 2, i 0, w "Local\jarvis-stop") p .r0'
  ${If} $0 P<> 0
    System::Call 'kernel32::SetEvent(p r0)'
    System::Call 'kernel32::CloseHandle(p r0)'
    Sleep 2500
  ${EndIf}
  ${Do}
    ${IfNot} ${FileExists} "$INSTDIR\python\pythonw.exe"
      ${Break}
    ${EndIf}
    ClearErrors
    Delete "$INSTDIR\python\pythonw.exe"
    ${IfNot} ${Errors}
      ${Break}
    ${EndIf}
    ${If} ${Cmd} `MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Please close Jarvis's window first." /SD IDCANCEL IDCANCEL`
      Abort
    ${EndIf}
  ${Loop}
!macroend

Section
  !insertmacro CloseJarvis
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\code"
  SetOutPath "$INSTDIR"
  File /r "${FILES}/*"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateShortcut "$SMPROGRAMS\Jarvis.lnk" "$INSTDIR\Jarvis.exe"
  WriteRegStr HKCU "${UNINSTALL}" "DisplayName" "Jarvis"
  WriteRegStr HKCU "${UNINSTALL}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTALL}" "DisplayIcon" "$INSTDIR\Jarvis.exe"
  WriteRegStr HKCU "${UNINSTALL}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegDWORD HKCU "${UNINSTALL}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL}" "NoRepair" 1
SectionEnd

; His settings, memory and voices stay, for when the user installs him again.
Section "Uninstall"
  !insertmacro CloseJarvis
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\code"
  Delete "$INSTDIR\bin\jarvis.cmd"
  RMDir "$INSTDIR\bin"
  Delete "$INSTDIR\Jarvis.exe"
  Delete "$INSTDIR\jarvis.ico"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\Jarvis.lnk"
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "Jarvis"
  DeleteRegKey HKCU "Software\Classes\AppUserModelId\Jarvis"
  DeleteRegKey HKCU "${UNINSTALL}"
SectionEnd
