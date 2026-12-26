@echo off
rem FreeRouter menu. Deploy copies the stack files only and starts nothing.
cd /d "%~dp0"
set HOST=lex@scutiserver1.local
set DEST=/media/ZimaOS-HD/Apps/ModelEngines/FreeRouter
if /i "%~1"=="deploy" goto deploy
if /i "%~1"=="chat" goto chat
if /i "%~1"=="update" goto update
if /i "%~1"=="setup-update" goto setupupdate
if /i "%~1"=="setup-providers" goto setupproviders
if /i "%~1"=="omni-weekly" goto omniweekly
if /i "%~1"=="omni-report" goto omnireport
if /i "%~1"=="llm-weekly" goto llmweekly
if /i "%~1"=="llm-report" goto llmreport

:menu
echo.
echo FreeRouter
echo.
echo   1  Deploy ^(copy the stack files to the server, starts nothing^)
echo   2  OmniRoute benchmark and adjustments
echo   3  OmniRoute reliability report ^(last 7 days, asks before reordering combos^)
echo   4  FreeLLMAPI benchmark and adjustments
echo   5  FreeLLMAPI reliability report ^(last 7 days, asks before reordering combos^)
echo   6  Test a real chat ^(sends three small requests with the key in .env.client^)
echo   U  Update FreeRouter on the server and restart it ^(no password after option S^)
echo   S  Set up updates without a password ^(once, asks first^)
echo   P  Set up the automatic updates of the providers ^(once, asks first^)
echo   Q  Quit
echo.
choice /c 123456USPQ /n /m "What do you want to do? "
if errorlevel 10 exit /b 0
if errorlevel 9 goto setupproviders
if errorlevel 8 goto setupupdate
if errorlevel 7 goto update
if errorlevel 6 goto chat
if errorlevel 5 goto llmreport
if errorlevel 4 goto llmweekly
if errorlevel 3 goto omnireport
if errorlevel 2 goto omniweekly

:deploy
echo Copying FreeRouter to %HOST%:%DEST% ...
call :pack || goto fail
scp "%TEMP%\freerouter.tgz" %HOST%:/tmp/ || goto fail
rem The folder belongs to root, so unpacking needs sudo and its password.
rem Both source folders are replaced whole: a file deleted here would otherwise stay there and break the build.
ssh -t %HOST% "sudo sh -c 'umask 022; mkdir -p %DEST% && rm -rf %DEST%/src %DEST%/frontend/src && tar -xzf /tmp/freerouter.tgz --no-same-owner --no-same-permissions -C %DEST%' && rm /tmp/freerouter.tgz" || goto fail
del "%TEMP%\freerouter.tgz"
rem DOCKER_CONFIG: /root is read-only on ZimaOS and the image builder must write there.
echo Done. On the server: sudo DOCKER_CONFIG=/tmp/docker-config-root docker compose up -d --build
pause
exit /b 0

:update
call :pack || goto fail
scp "%TEMP%\freerouter.tgz" %HOST%:/tmp/ || goto fail
del "%TEMP%\freerouter.tgz"
ssh %HOST% "sudo -n /opt/freerouter/update"
pause
exit /b %errorlevel%

:setupupdate
scp tools\server_update.sh tools\install_update.sh %HOST%:/tmp/ || goto fail
ssh -t %HOST% "sudo bash /tmp/install_update.sh /tmp/server_update.sh"
pause
exit /b %errorlevel%

:setupproviders
scp tools\provider_updates.py tools\install_provider_updates.sh %HOST%:/tmp/ || goto fail
ssh -t %HOST% "sudo bash /tmp/install_provider_updates.sh /tmp/provider_updates.py"
pause
exit /b %errorlevel%

:chat
python tools\chat_check.py
pause
exit /b %errorlevel%

:pack
rem .env files and data folders are never copied; what the server already has stays.
tar -czf "%TEMP%\freerouter.tgz" --exclude=.env --exclude=.env.client --exclude=.env.local --exclude=data --exclude=.analysis --exclude=__pycache__ --exclude=node_modules --exclude=.impeccable docker-compose.yml Dockerfile .dockerignore .env.example pyproject.toml uv.lock src frontend providers
exit /b %errorlevel%

:omniweekly
uv run --no-project tools\combos.py omniroute weekly
pause
exit /b %errorlevel%

:omnireport
uv run --no-project tools\combos.py omniroute report
pause
exit /b %errorlevel%

:llmweekly
uv run --no-project tools\combos.py freellmapi weekly
pause
exit /b %errorlevel%

:llmreport
uv run --no-project tools\combos.py freellmapi report
pause
exit /b %errorlevel%

:fail
echo Copy failed.
pause
exit /b 1
