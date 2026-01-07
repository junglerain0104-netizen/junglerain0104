@echo off
chcp 65001 >nul
title 地理空间数据格式转换工具

echo ========================================
echo   地理空间数据格式转换工具 - GUI版本
echo ========================================
echo.

:: 检查Python是否安装
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未检测到Python，请先安装Python 3.7+
    echo.
    echo 下载地址: https://www.python.org/downloads/
    echo 或使用Anaconda: https://www.anaconda.com/
    pause
    exit /b 1
)

echo [信息] 检测到Python环境
python --version
echo.

:: 检查依赖包
echo [信息] 检查依赖包...
python -c "import geopandas" >nul 2>&1
if errorlevel 1 (
    echo [警告] geopandas未安装
    echo.
    echo 请运行以下命令安装依赖:
    echo   pip install -r requirements_gui.txt
    echo.
    echo 或使用Anaconda:
    echo   conda install -c conda-forge geopandas folium openpyxl
    echo.
    set /p install="是否现在安装依赖? (y/n): "
    if /i "%install%"=="y" (
        echo.
        echo [信息] 正在安装依赖包...
        pip install -r requirements_gui.txt
        if errorlevel 1 (
            echo [错误] 依赖安装失败，请手动安装
            pause
            exit /b 1
        )
    ) else (
        pause
        exit /b 1
    )
)

echo [信息] 依赖包检查完成
echo.

:: 启动程序
echo [信息] 正在启动程序...
echo.
python convert_geodata_gui.py

if errorlevel 1 (
    echo.
    echo [错误] 程序运行失败
    pause
)

