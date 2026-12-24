Unicode true
!include "x64.nsh"
Name "Bebu 0.1 Preview"
OutFile "../dist/Bebu-0.1-Windows-x64-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\Bebu"
RequestExecutionLevel user
SetCompressor /SOLID lzma
ShowInstDetails show
Page instfiles
UninstPage uninstConfirm
UninstPage instfiles
Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_OK "Bebu requires 64-bit Windows."
    Abort
  ${EndIf}
  MessageBox MB_OKCANCEL "Install Bebu for your account? Setup downloads Python and caption dependencies. First launch downloads a 465 MB speech model. Internet required." IDOK +2
  Abort
FunctionEnd
Section
  SetOutPath "$INSTDIR"
  File "../bebu.py"
  File "../caption_core.py"
  File "../languages.json"
  File "playback.py"
  File "requirements.txt"
  File "${TOOLS}/uv.exe"
  File "${TOOLS}/LICENSE-MIT"
  File "${TOOLS}/LICENSE-APACHE"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Bebu" "DisplayName" "Bebu (Preview)"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Bebu" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  System::Call 'Kernel32::SetEnvironmentVariable(t "UV_PYTHON_INSTALL_DIR", t "$INSTDIR\runtime") i.r0'
  DetailPrint "Downloading Python 3.12..."
  nsExec::ExecToLog '"$INSTDIR\uv.exe" --no-config venv --managed-python --python 3.12 --allow-existing "$INSTDIR\env"'
  Pop $0
  StrCmp $0 0 +2
  Goto failed
  DetailPrint "Installing caption engine..."
  nsExec::ExecToLog '"$INSTDIR\uv.exe" --no-config pip install --python "$INSTDIR\env\Scripts\python.exe" --require-hashes --only-binary :all: -r "$INSTDIR\requirements.txt"'
  Pop $0
  StrCmp $0 0 +2
  Goto failed
  nsExec::ExecToLog '"$INSTDIR\env\Scripts\python.exe" -c "import tkinter, faster_whisper, pyaudiowpatch, soxr, bebu"'
  Pop $0
  StrCmp $0 0 +2
  Goto failed
  CreateShortcut "$DESKTOP\Bebu.lnk" "$INSTDIR\env\Scripts\pythonw.exe" '"$INSTDIR\bebu.py"'
  CreateShortcut "$SMPROGRAMS\Bebu.lnk" "$INSTDIR\env\Scripts\pythonw.exe" '"$INSTDIR\bebu.py"'
  Goto done
failed:
  MessageBox MB_OK "Bebu setup failed. Check the installation details and your internet connection. A Microsoft Visual C++ x64 runtime may be required. Retry setup or remove Bebu in Installed apps."
  SetErrorLevel 1
  Abort
done:
SectionEnd
Section "Uninstall"
  Delete "$DESKTOP\Bebu.lnk"
  Delete "$SMPROGRAMS\Bebu.lnk"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Bebu"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\env"
  RMDir /r "$INSTDIR\__pycache__"
  Delete "$INSTDIR\bebu.py"
  Delete "$INSTDIR\caption_core.py"
  Delete "$INSTDIR\playback.py"
  Delete "$INSTDIR\languages.json"
  Delete "$INSTDIR\requirements.txt"
  Delete "$INSTDIR\uv.exe"
  Delete "$INSTDIR\LICENSE-MIT"
  Delete "$INSTDIR\LICENSE-APACHE"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
