!include "MUI2.nsh"
!ifndef SOURCE_DIR
  !error "Pass /DSOURCE_DIR=<Flutter Windows Release directory>"
!endif
!ifndef OUTPUT_FILE
  !error "Pass /DOUTPUT_FILE=<installer EXE path>"
!endif

Unicode true
Name "GM SmartBus Client Admin"
OutFile "${OUTPUT_FILE}"
InstallDir "$LOCALAPPDATA\GM SmartBus\Client Admin"
RequestExecutionLevel user
SetCompressor /SOLID lzma
BrandingText "GM SmartBus"
VIProductVersion "0.1.5.0"
VIAddVersionKey "ProductName" "GM SmartBus Client Admin"
VIAddVersionKey "FileDescription" "GM SmartBus Client Admin installer"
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
  CreateShortCut "$SMPROGRAMS\GM SmartBus\Client Admin.lnk" "$INSTDIR\gm_smartbus_client_admin.exe"
  CreateShortCut "$DESKTOP\GM SmartBus Client Admin.lnk" "$INSTDIR\gm_smartbus_client_admin.exe"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\GMSmartBusClientAdmin" "DisplayName" "GM SmartBus Client Admin"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\GMSmartBusClientAdmin" "DisplayVersion" "0.1.5"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\GMSmartBusClientAdmin" "Publisher" "Gaurav Media"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\GMSmartBusClientAdmin" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\GM SmartBus Client Admin.lnk"
  Delete "$SMPROGRAMS\GM SmartBus\Client Admin.lnk"
  RMDir "$SMPROGRAMS\GM SmartBus"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\GMSmartBusClientAdmin"
SectionEnd
