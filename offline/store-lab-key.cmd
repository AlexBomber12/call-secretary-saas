@echo off
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0wsl_lab.ps1" -Mode store-key
if errorlevel 1 (
  echo Key was not saved.
) else (
  echo Lab key saved for this Windows user. No calls started.
)
pause
