!include "MUI2.nsh"
!ifndef SOURCE_DIR
  !error "Pass /DSOURCE_DIR=<Flutter Windows Release directory>"
!endif
!ifndef OUTPUT_FILE
  !error "Pass /DOUTPUT_FILE=<installer EXE path>"
!endif

Unicode true
Name "GM SmartBus Super Admin"
OutFile "${OUTPUT_FILE}"
InstallDir "$LOCALAPPDATA\GM SmartBus\Super Admin"
RequestExecutionLevel user
SetCompressor /SOLID lzma
BrandingText "GM SmartBus"
VIProductVersion "0.1.5.0"
VIAddVersionKey "ProductName" "GM SmartBus Super Admin"
VIAddVersionKey "FileDescription" "GM SmartBus Super Admin installer"
VIAddVersionKey "FileVersion" "0.1.5"
VIAddVersionKey "LegalCopyright" "Gaurav Media"
!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Section "Install"
  SetOutPath "$INSTDIR"
  File /r "${SOURCE_DIR}\*"
  CreateDirectory "$SMPROGRAMS\GM SmartBus"
  CreateShortCut "$SMPROGRAMS\GM SmartBus\Super Admin.lnk" "$INSTDIR\gm_smartbus_super_admin.exe"
  CreateShortCut "$DESKTOP\GM SmartBus Super Admin.lnk" "$INSTDIR\gm_smartbus_super_admin.exe"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\GMSmartBusSuperAdmin" "DisplayName" "GM SmartBus Super Admin"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\GMSmartBusSuperAdmin" "DisplayVersion" "0.1.5"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\GMSmartBusSuperAdmin" "Publisher" "Gaurav Media"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\GMSmartBusSuperAdmin" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\GM SmartBus Super Admin.lnk"
  Delete "$SMPROGRAMS\GM SmartBus\Super Admin.lnk"
  RMDir "$SMPROGRAMS\GM SmartBus"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\GMSmartBusSuperAdmin"
SectionEnd
