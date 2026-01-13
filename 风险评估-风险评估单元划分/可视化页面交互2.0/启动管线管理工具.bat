@echo off
chcp 65001 >nul
title 管线管理工具启动器

echo ============================================================
echo             🛠️ 管线管理工具 - 启动器
echo ============================================================
echo.

:: 检查Python环境
echo [1/4] 正在检查Python环境...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo ❌ 错误：未检测到Python环境
    echo    请先安装Python 3.7+
    pause
    exit /b 1
)

:: 显示Python版本
for /f "tokens=2" %%i in ('python --version 2^>^&1') do set PYTHON_VERSION=%%i
echo ✓ Python版本: %PYTHON_VERSION%
echo.

:: 检查必要的库
echo [2/4] 正在检查依赖库...
python -c "import flask" >nul 2>&1
if %errorlevel% neq 0 (
    echo ⚠️ 缺少flask库，正在安装...
    pip install flask flask-cors
)

python -c "import geopandas" >nul 2>&1
if %errorlevel% neq 0 (
    echo ⚠️ 缺少geopandas库，正在安装...
    pip install geopandas
)

echo ✓ 依赖检查完成
echo.

:: 检查服务器脚本
echo [3/4] 正在检查脚本文件...
if not exist "pipeline_manager_server.py" (
    echo ❌ 错误：找不到pipeline_manager_server.py
    echo    请确认在正确的目录下运行此脚本
    pause
    exit /b 1
)
echo ✓ 服务器脚本存在
echo.

:: 检查数据文件
echo [4/4] 正在检查数据文件...
if not exist "精准版_管线匹配道路结果.shp" (
    echo ⚠️ 警告：当前目录未找到数据文件
    echo.
    echo 💡 请选择操作：
    echo    1. 继续启动（服务器会尝试从其他位置加载数据）
    echo    2. 先检查数据（运行数据检查工具）
    echo    3. 退出
    echo.
    choice /c 123 /n /m "请选择 [1/2/3]: "
    
    if errorlevel 3 exit /b 0
    if errorlevel 2 (
        python 准备数据.py
        pause
        exit /b 0
    )
    echo.
    echo 继续启动服务器...
) else (
    echo ✓ 数据文件存在
)
echo.

echo ============================================================
echo                    🚀 启动服务器
echo ============================================================
echo.
echo 服务器即将启动，浏览器将自动打开...
echo.
echo 访问地址: http://localhost:5001
echo.
echo 按 Ctrl+C 可以停止服务器
echo ============================================================
echo.

:: 延迟2秒后打开浏览器
start /b timeout /t 2 /nobreak >nul && start http://localhost:5001

:: 启动服务器
python pipeline_manager_server.py

pause

