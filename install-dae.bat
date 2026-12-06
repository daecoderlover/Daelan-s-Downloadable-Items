@echo off
set "INSTALL_DIR=%LOCALAPPDATA%\Programs\DaelanCLI"
if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"
curl -sL "https://githubusercontent.com" -o "%INSTALL_DIR%\dae.py"
echo @echo off > "%INSTALL_DIR%\dae.bat"
echo python "%INSTALL_DIR%\dae.py" %%* >> "%INSTALL_DIR%\dae.bat"
echo @echo off > "%INSTALL_DIR%\pkg.bat"
echo if /i "%%1"=="update" if /i "%%2"=="dae" (python "%INSTALL_DIR%\dae.py" pkg update dae & exit /b) >> "%INSTALL_DIR%\pkg.bat"
echo if /i "%%1"=="install" if /i "%%2"=="dae" (python "%INSTALL_DIR%\dae.py" pkg install dae & exit /b) >> "%INSTALL_DIR%\pkg.bat"
powershell -NoProfile -Command "$p = [Environment]::GetEnvironmentVariable('Path','User'); if ($p -notlike '*DaelanCLI*') { [Environment]::SetEnvironmentVariable('Path', $p + ';%INSTALL_DIR%', 'User') }"
echo Installed Daelan CLI! Open a new CMD or PowerShell window and type: dae
pause
