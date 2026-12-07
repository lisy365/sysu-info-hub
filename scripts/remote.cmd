@echo off
rem ==========================================================================
rem  sysu-info-hub production server entrypoint (Aliyun 8.138.242.92)
rem
rem  Usage:
rem    scripts\remote.cmd run <local-script.sh>          run script via ssh stdin
rem    scripts\remote.cmd put <local-file> <remote-path> upload one file
rem
rem  Why .cmd instead of .ps1: PowerShell ExecutionPolicy is Restricted here,
rem  so .ps1 cannot run directly; .cmd is unaffected.
rem
rem  Key: <repo>\.deploy-keys\aliyun_deploy (git-ignored, never commit)
rem  See: cloud\deploy\SERVER-RUNBOOK.md
rem ==========================================================================
setlocal

set "KEY=%~dp0..\.deploy-keys\aliyun_deploy"
set "KH=%~dp0..\.deploy-keys\known_hosts"
set "TARGET=root@8.138.242.92"
set "SSHOPTS=-i ""%KEY%"" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=15 -o StrictHostKeyChecking=yes -o UserKnownHostsFile=""%KH%"" -o LogLevel=ERROR"

if /i "%~1"=="run" goto run
if /i "%~1"=="put" goto put
goto usage

:run
if "%~2"=="" goto usage
if not exist "%~2" (
  echo [remote.cmd] local script not found: %~2
  exit /b 2
)
ssh %SSHOPTS% -p 22 %TARGET% bash -s < "%~2"
exit /b %ERRORLEVEL%

:put
if "%~2"=="" goto usage
if "%~3"=="" goto usage
if not exist "%~2" (
  echo [remote.cmd] local file not found: %~2
  exit /b 2
)
scp %SSHOPTS% -P 22 "%~2" "%TARGET%:%~3"
exit /b %ERRORLEVEL%

:usage
echo Usage:
echo   scripts\remote.cmd run ^<local-script.sh^>
echo   scripts\remote.cmd put ^<local-file^> ^<remote-path^>
exit /b 2
