#!/bin/bash
# 地理空间数据格式转换工具 - 启动脚本 (Linux/Mac)

echo "========================================"
echo "  地理空间数据格式转换工具 - GUI版本"
echo "========================================"
echo ""

# 检查Python是否安装
if ! command -v python3 &> /dev/null; then
    if ! command -v python &> /dev/null; then
        echo "[错误] 未检测到Python，请先安装Python 3.7+"
        echo ""
        echo "安装方法:"
        echo "  Ubuntu/Debian: sudo apt install python3 python3-pip"
        echo "  macOS: brew install python3"
        echo "  或访问: https://www.python.org/downloads/"
        exit 1
    else
        PYTHON_CMD="python"
    fi
else
    PYTHON_CMD="python3"
fi

echo "[信息] 检测到Python环境"
$PYTHON_CMD --version
echo ""

# 检查依赖包
echo "[信息] 检查依赖包..."
$PYTHON_CMD -c "import geopandas" 2>/dev/null
if [ $? -ne 0 ]; then
    echo "[警告] geopandas未安装"
    echo ""
    echo "请运行以下命令安装依赖:"
    echo "  pip3 install -r requirements_gui.txt"
    echo ""
    echo "或使用Anaconda:"
    echo "  conda install -c conda-forge geopandas folium openpyxl"
    echo ""
    read -p "是否现在安装依赖? (y/n): " install
    if [ "$install" = "y" ] || [ "$install" = "Y" ]; then
        echo ""
        echo "[信息] 正在安装依赖包..."
        pip3 install -r requirements_gui.txt
        if [ $? -ne 0 ]; then
            echo "[错误] 依赖安装失败，请手动安装"
            exit 1
        fi
    else
        exit 1
    fi
fi

echo "[信息] 依赖包检查完成"
echo ""

# 启动程序
echo "[信息] 正在启动程序..."
echo ""
$PYTHON_CMD convert_geodata_gui.py

if [ $? -ne 0 ]; then
    echo ""
    echo "[错误] 程序运行失败"
    read -p "按回车键退出..."
fi

