@echo off
REM 3D Tiles服务部署脚本（Windows）
chcp 65001 >nul

setlocal enabledelayedexpansion

REM ==================== 配置变量 ====================
set NGINX_DIR=C:\nginx
set TILES_DATA_DIR=%NGINX_DIR%\html\3dtiles
set NGINX_CONF_SRC=%~dp0nginx_3dtiles.conf
set NGINX_CONF_DEST=%NGINX_DIR%\conf\conf.d\3dtiles.conf

echo ========================================================================
echo 🚀 3D Tiles服务部署工具 (Windows)
echo ========================================================================
echo.

REM ==================== 检查Nginx ====================
echo [1/5] 检查Nginx安装...
if not exist "%NGINX_DIR%\nginx.exe" (
    echo ❌ 错误: 找不到Nginx
    echo.
    echo 请先安装Nginx:
    echo 1. 下载: http://nginx.org/en/download.html
    echo 2. 解压到: %NGINX_DIR%
    echo.
    pause
    exit /b 1
)
echo ✅ Nginx已安装: %NGINX_DIR%
echo.

REM ==================== 检查数据目录 ====================
echo [2/5] 检查3D Tiles数据...
if not exist "%TILES_DATA_DIR%" (
    echo ⚠️  数据目录不存在: %TILES_DATA_DIR%
    set /p create_dir="是否创建目录? (Y/N): "
    if /i "!create_dir!"=="Y" (
        mkdir "%TILES_DATA_DIR%"
        echo ✅ 已创建目录
    ) else (
        echo ❌ 需要数据目录才能继续
        pause
        exit /b 1
    )
)

if not exist "%TILES_DATA_DIR%\tileset.json" (
    echo ⚠️  警告: 找不到tileset.json
    echo    请将3D Tiles数据复制到: %TILES_DATA_DIR%
    echo.
    set /p continue_anyway="是否继续? (Y/N): "
    if /i not "!continue_anyway!"=="Y" (
        pause
        exit /b 1
    )
) else (
    echo ✅ 找到tileset.json
)
echo.

REM ==================== 备份现有配置 ====================
echo [3/5] 备份现有配置...
if not exist "%NGINX_DIR%\conf\conf.d" (
    mkdir "%NGINX_DIR%\conf\conf.d"
)

if exist "%NGINX_CONF_DEST%" (
    set backup_file=%NGINX_CONF_DEST%.backup.%date:~0,4%%date:~5,2%%date:~8,2%_%time:~0,2%%time:~3,2%%time:~6,2%
    set backup_file=!backup_file: =0!
    copy "%NGINX_CONF_DEST%" "!backup_file!" >nul
    echo ✅ 已备份现有配置
) else (
    echo ℹ️  无需备份（首次配置）
)
echo.

REM ==================== 复制配置文件 ====================
echo [4/5] 配置Nginx...
if not exist "%NGINX_CONF_SRC%" (
    echo ❌ 错误: 找不到配置文件: %NGINX_CONF_SRC%
    pause
    exit /b 1
)

REM 复制并修改配置文件（替换路径为Windows格式）
powershell -Command "(Get-Content '%NGINX_CONF_SRC%') -replace '/var/www/html', 'C:/nginx/html' -replace '/var/log/nginx', 'C:/nginx/logs' | Set-Content '%NGINX_CONF_DEST%'"
echo ✅ 已复制并配置Nginx配置文件
echo.

REM 修改主配置文件以包含conf.d目录
findstr /C:"include conf.d/*.conf" "%NGINX_DIR%\conf\nginx.conf" >nul
if errorlevel 1 (
    echo.
    echo ⚠️  需要修改nginx.conf以包含配置目录
    echo.
    echo 请手动在 %NGINX_DIR%\conf\nginx.conf 的 http 块中添加:
    echo     include conf.d/*.conf;
    echo.
    set /p edit_conf="是否现在打开配置文件编辑? (Y/N): "
    if /i "!edit_conf!"=="Y" (
        notepad "%NGINX_DIR%\conf\nginx.conf"
    )
)

REM ==================== 测试配置 ====================
echo [5/5] 测试Nginx配置...
cd /d %NGINX_DIR%
nginx -t
if errorlevel 1 (
    echo.
    echo ❌ Nginx配置测试失败
    echo    请检查配置文件
    pause
    exit /b 1
)
echo ✅ Nginx配置测试通过
echo.

REM ==================== 重启Nginx ====================
echo 重启Nginx服务...

REM 停止现有Nginx进程
tasklist /FI "IMAGENAME eq nginx.exe" 2>NUL | find /I /N "nginx.exe">NUL
if "%ERRORLEVEL%"=="0" (
    taskkill /F /IM nginx.exe >nul 2>&1
    timeout /t 2 /nobreak >nul
    echo ✅ 已停止现有Nginx进程
)

REM 启动Nginx
start "" "%NGINX_DIR%\nginx.exe"
timeout /t 2 /nobreak >nul

REM 检查是否启动成功
tasklist /FI "IMAGENAME eq nginx.exe" 2>NUL | find /I /N "nginx.exe">NUL
if "%ERRORLEVEL%"=="0" (
    echo ✅ Nginx服务启动成功
) else (
    echo ❌ Nginx服务启动失败
    echo    请检查错误日志: %NGINX_DIR%\logs\error.log
    pause
    exit /b 1
)
echo.

REM ==================== 显示访问信息 ====================
echo ========================================================================
echo ✅ 部署完成！
echo ========================================================================
echo.
echo 📍 3D Tiles服务访问地址:
echo    - 本地: http://localhost/3dtiles/tileset.json
echo.
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /C:"IPv4"') do (
    set ip=%%a
    set ip=!ip: =!
    if not "!ip!"=="" (
        echo    - 局域网: http://!ip!/3dtiles/tileset.json
    )
)
echo.
echo 📁 数据目录: %TILES_DATA_DIR%
echo ⚙️  配置文件: %NGINX_CONF_DEST%
echo 📝 日志目录: %NGINX_DIR%\logs
echo.
echo 🧪 测试命令:
echo    curl http://localhost/3dtiles/tileset.json
echo.
echo 🔧 管理命令:
echo    启动: cd %NGINX_DIR% ^&^& start nginx
echo    停止: cd %NGINX_DIR% ^&^& nginx -s stop
echo    重载: cd %NGINX_DIR% ^&^& nginx -s reload
echo    测试: cd %NGINX_DIR% ^&^& nginx -t
echo.

REM ==================== 测试访问 ====================
echo 正在测试服务...
timeout /t 2 /nobreak >nul

curl -s http://localhost/3dtiles/tileset.json >nul 2>&1
if errorlevel 1 (
    echo ⚠️  无法访问tileset.json，请检查数据文件是否存在
) else (
    echo ✅ 服务测试通过！
)

echo.
echo 按任意键打开浏览器测试...
pause >nul

start http://localhost/3dtiles/tileset.json

echo.
pause

