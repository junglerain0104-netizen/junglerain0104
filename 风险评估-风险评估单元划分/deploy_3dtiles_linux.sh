#!/bin/bash
# 3D Tiles服务部署脚本（Linux）

set -e

# ==================== 配置变量 ====================
TILES_DATA_DIR="/var/www/html/3dtiles"          # 3D Tiles数据目录
NGINX_CONF_SRC="./nginx_3dtiles.conf"           # 源配置文件
NGINX_CONF_DEST="/etc/nginx/sites-available/3dtiles.conf"  # 目标配置文件
NGINX_SITES_ENABLED="/etc/nginx/sites-enabled"

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# ==================== 函数定义 ====================

print_header() {
    echo ""
    echo "========================================================================"
    echo -e "${GREEN}$1${NC}"
    echo "========================================================================"
}

print_error() {
    echo -e "${RED}❌ 错误: $1${NC}"
}

print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

check_root() {
    if [ "$EUID" -ne 0 ]; then 
        print_error "请使用root权限运行此脚本"
        echo "使用方法: sudo bash $0"
        exit 1
    fi
}

check_nginx_installed() {
    if ! command -v nginx &> /dev/null; then
        print_error "未安装Nginx"
        echo ""
        echo "请先安装Nginx:"
        echo "  Ubuntu/Debian: sudo apt-get install nginx"
        echo "  CentOS/RHEL:   sudo yum install nginx"
        exit 1
    fi
    print_success "Nginx已安装: $(nginx -v 2>&1)"
}

check_tiles_data() {
    if [ ! -d "$TILES_DATA_DIR" ]; then
        print_warning "3D Tiles数据目录不存在: $TILES_DATA_DIR"
        read -p "是否创建目录? (y/n): " create_dir
        if [ "$create_dir" = "y" ]; then
            mkdir -p "$TILES_DATA_DIR"
            print_success "已创建目录: $TILES_DATA_DIR"
        else
            print_error "需要3D Tiles数据目录才能继续"
            exit 1
        fi
    fi
    
    if [ ! -f "$TILES_DATA_DIR/tileset.json" ]; then
        print_warning "找不到tileset.json文件"
        echo "请将3D Tiles数据复制到: $TILES_DATA_DIR"
        echo ""
        read -p "是否继续? (y/n): " continue_anyway
        if [ "$continue_anyway" != "y" ]; then
            exit 1
        fi
    else
        print_success "找到tileset.json"
    fi
}

backup_existing_config() {
    if [ -f "$NGINX_CONF_DEST" ]; then
        backup_file="${NGINX_CONF_DEST}.backup.$(date +%Y%m%d_%H%M%S)"
        cp "$NGINX_CONF_DEST" "$backup_file"
        print_success "已备份现有配置: $backup_file"
    fi
}

copy_nginx_config() {
    if [ ! -f "$NGINX_CONF_SRC" ]; then
        print_error "找不到配置文件: $NGINX_CONF_SRC"
        exit 1
    fi
    
    # 复制配置文件
    cp "$NGINX_CONF_SRC" "$NGINX_CONF_DEST"
    print_success "已复制Nginx配置文件"
    
    # 创建符号链接
    if [ ! -L "$NGINX_SITES_ENABLED/3dtiles.conf" ]; then
        ln -s "$NGINX_CONF_DEST" "$NGINX_SITES_ENABLED/3dtiles.conf"
        print_success "已创建符号链接"
    fi
}

test_nginx_config() {
    echo ""
    echo "测试Nginx配置..."
    if nginx -t; then
        print_success "Nginx配置测试通过"
        return 0
    else
        print_error "Nginx配置测试失败"
        return 1
    fi
}

restart_nginx() {
    echo ""
    echo "重启Nginx服务..."
    
    if systemctl restart nginx; then
        print_success "Nginx服务重启成功"
    elif service nginx restart; then
        print_success "Nginx服务重启成功"
    else
        print_error "Nginx服务重启失败"
        exit 1
    fi
}

print_access_info() {
    local ip=$(hostname -I | awk '{print $1}')
    
    echo ""
    print_header "部署完成！"
    echo ""
    echo "📍 3D Tiles服务访问地址:"
    echo "   - 本地: http://localhost/3dtiles/tileset.json"
    echo "   - 局域网: http://${ip}/3dtiles/tileset.json"
    echo ""
    echo "📁 数据目录: $TILES_DATA_DIR"
    echo "⚙️  配置文件: $NGINX_CONF_DEST"
    echo "📝 日志文件:"
    echo "   - 访问日志: /var/log/nginx/3dtiles_access.log"
    echo "   - 错误日志: /var/log/nginx/3dtiles_error.log"
    echo ""
    echo "🧪 测试命令:"
    echo "   curl http://localhost/3dtiles/tileset.json"
    echo ""
    echo "🔧 管理命令:"
    echo "   查看状态: systemctl status nginx"
    echo "   重启服务: systemctl restart nginx"
    echo "   查看日志: tail -f /var/log/nginx/3dtiles_access.log"
    echo ""
}

# ==================== 主流程 ====================

main() {
    print_header "🚀 3D Tiles服务部署工具"
    
    # 1. 检查root权限
    check_root
    
    # 2. 检查Nginx是否安装
    print_header "步骤 1/6: 检查环境"
    check_nginx_installed
    
    # 3. 检查3D Tiles数据
    print_header "步骤 2/6: 检查3D Tiles数据"
    check_tiles_data
    
    # 4. 备份现有配置
    print_header "步骤 3/6: 备份现有配置"
    backup_existing_config
    
    # 5. 复制配置文件
    print_header "步骤 4/6: 配置Nginx"
    copy_nginx_config
    
    # 6. 测试配置
    print_header "步骤 5/6: 测试配置"
    if ! test_nginx_config; then
        print_error "配置测试失败，请检查配置文件"
        exit 1
    fi
    
    # 7. 重启Nginx
    print_header "步骤 6/6: 重启Nginx"
    restart_nginx
    
    # 8. 显示访问信息
    print_access_info
    
    # 9. 测试访问
    echo "正在测试服务..."
    sleep 2
    if curl -s http://localhost/3dtiles/tileset.json > /dev/null; then
        print_success "服务测试通过！"
    else
        print_warning "无法访问tileset.json，请检查数据文件是否存在"
    fi
}

# 执行主流程
main

