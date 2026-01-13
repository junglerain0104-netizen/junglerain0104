# 🌐 Nginx发布3D Tiles图层服务完整指南

## 📌 什么是3D Tiles？

**3D Tiles** 是Cesium开发的开放标准，用于流式传输和渲染大规模3D地理空间数据。

### 常见用途
- 倾斜摄影模型
- BIM建筑模型
- 点云数据
- 城市级3D场景
- 地下管线3D可视化

### 文件结构
```
3dtiles/
├── tileset.json          # 主文件（元数据）
└── tiles/                # 瓦片数据
    ├── 0/
    │   ├── 0.b3dm       # 建筑模型
    │   ├── 1.b3dm
    │   └── ...
    ├── 1/
    └── ...
```

---

## 🚀 方式1：基础配置（快速部署）

### 步骤1：准备3D Tiles数据

将3D Tiles数据放到Nginx的web目录：

```bash
# Linux示例
/var/www/html/3dtiles/
├── tileset.json
└── tiles/

# Windows示例
C:\nginx\html\3dtiles\
├── tileset.json
└── tiles\
```

---

### 步骤2：配置Nginx

编辑 `nginx.conf` 或创建站点配置文件：

**位置**：
- Linux: `/etc/nginx/nginx.conf` 或 `/etc/nginx/sites-available/default`
- Windows: `C:\nginx\conf\nginx.conf`

**配置内容**：

```nginx
server {
    listen 80;
    server_name localhost;  # 改为您的域名或IP
    
    # 静态文件根目录
    root /var/www/html;  # Linux
    # root C:/nginx/html;  # Windows
    
    # 开启gzip压缩（提高传输速度）
    gzip on;
    gzip_vary on;
    gzip_min_length 1024;
    gzip_types application/json application/octet-stream;
    
    # 3D Tiles服务
    location /3dtiles/ {
        # 允许跨域访问（CORS）- 重要！
        add_header 'Access-Control-Allow-Origin' '*' always;
        add_header 'Access-Control-Allow-Methods' 'GET, OPTIONS' always;
        add_header 'Access-Control-Allow-Headers' 'DNT,User-Agent,X-Requested-With,If-Modified-Since,Cache-Control,Content-Type,Range' always;
        
        # 处理OPTIONS预检请求
        if ($request_method = 'OPTIONS') {
            add_header 'Access-Control-Allow-Origin' '*';
            add_header 'Access-Control-Allow-Methods' 'GET, OPTIONS';
            add_header 'Access-Control-Max-Age' 1728000;
            add_header 'Content-Type' 'text/plain; charset=utf-8';
            add_header 'Content-Length' 0;
            return 204;
        }
        
        # 设置MIME类型
        types {
            application/json json;
            application/octet-stream b3dm pnts i3dm cmpt;
        }
        
        # 缓存控制
        expires 7d;
        add_header Cache-Control "public, immutable";
        
        # 自动索引（可选，用于调试）
        # autoindex on;
    }
    
    # 主页面
    location / {
        index index.html;
        try_files $uri $uri/ =404;
    }
}
```

---

### 步骤3：重启Nginx

```bash
# 测试配置文件是否正确
nginx -t

# 重启Nginx
# Linux
sudo systemctl restart nginx
# 或
sudo service nginx restart

# Windows
nginx -s reload
```

---

### 步骤4：测试访问

在浏览器中访问：

```
http://localhost/3dtiles/tileset.json
```

应该能看到JSON内容，类似：

```json
{
  "asset": {
    "version": "1.0"
  },
  "geometricError": 500,
  "root": {
    "boundingVolume": {
      "box": [...]
    },
    ...
  }
}
```

---

## 🎯 方式2：高级配置（生产环境推荐）

### 完整的Nginx配置

```nginx
# /etc/nginx/sites-available/3dtiles.conf

upstream 3dtiles_backend {
    # 如果有多个服务器，可以做负载均衡
    server 127.0.0.1:8080;
    # server 192.168.1.100:8080;
}

server {
    listen 80;
    listen [::]:80;
    server_name tiles.yourdomain.com;  # 改为您的域名
    
    # 日志配置
    access_log /var/log/nginx/3dtiles_access.log;
    error_log /var/log/nginx/3dtiles_error.log;
    
    # 文件大小限制
    client_max_body_size 100M;
    
    # 静态文件根目录
    root /data/3dtiles;
    
    # 开启gzip压缩
    gzip on;
    gzip_vary on;
    gzip_proxied any;
    gzip_comp_level 6;
    gzip_min_length 1024;
    gzip_buffers 16 8k;
    gzip_types 
        application/json
        application/octet-stream
        text/plain
        text/css
        application/javascript;
    
    # 3D Tiles主文件
    location ~ ^/(.+\.json)$ {
        # CORS配置
        add_header 'Access-Control-Allow-Origin' '*' always;
        add_header 'Access-Control-Allow-Methods' 'GET, OPTIONS' always;
        add_header 'Access-Control-Allow-Headers' 'DNT,User-Agent,X-Requested-With,If-Modified-Since,Cache-Control,Content-Type,Range' always;
        
        if ($request_method = 'OPTIONS') {
            add_header 'Access-Control-Allow-Origin' '*';
            add_header 'Access-Control-Allow-Methods' 'GET, OPTIONS';
            add_header 'Access-Control-Max-Age' 1728000;
            add_header 'Content-Type' 'text/plain; charset=utf-8';
            add_header 'Content-Length' 0;
            return 204;
        }
        
        # 缓存策略
        expires 1h;
        add_header Cache-Control "public, must-revalidate";
        
        # 设置MIME类型
        default_type application/json;
        
        try_files $uri =404;
    }
    
    # 3D Tiles瓦片文件
    location ~ \.(b3dm|pnts|i3dm|cmpt|glb|gltf)$ {
        # CORS配置
        add_header 'Access-Control-Allow-Origin' '*' always;
        add_header 'Access-Control-Allow-Methods' 'GET, OPTIONS' always;
        
        if ($request_method = 'OPTIONS') {
            add_header 'Access-Control-Allow-Origin' '*';
            add_header 'Access-Control-Allow-Methods' 'GET, OPTIONS';
            add_header 'Access-Control-Max-Age' 1728000;
            add_header 'Content-Type' 'text/plain; charset=utf-8';
            add_header 'Content-Length' 0;
            return 204;
        }
        
        # 长期缓存（瓦片文件通常不变）
        expires 30d;
        add_header Cache-Control "public, immutable";
        
        # 设置MIME类型
        types {
            application/octet-stream b3dm pnts i3dm cmpt;
            model/gltf+json gltf;
            model/gltf-binary glb;
        }
        
        # 支持断点续传
        add_header Accept-Ranges bytes;
        
        try_files $uri =404;
    }
    
    # 纹理文件
    location ~ \.(jpg|jpeg|png|webp|ktx|ktx2)$ {
        add_header 'Access-Control-Allow-Origin' '*' always;
        
        expires 30d;
        add_header Cache-Control "public, immutable";
        
        try_files $uri =404;
    }
    
    # 健康检查接口
    location /health {
        access_log off;
        return 200 "healthy\n";
        add_header Content-Type text/plain;
    }
}
```

---

## 🔧 方式3：使用Docker部署

### Dockerfile

```dockerfile
FROM nginx:alpine

# 复制3D Tiles数据
COPY ./3dtiles /usr/share/nginx/html/3dtiles

# 复制Nginx配置
COPY ./nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
```

### docker-compose.yml

```yaml
version: '3.8'

services:
  3dtiles-server:
    build: .
    ports:
      - "8080:80"
    volumes:
      - ./3dtiles:/usr/share/nginx/html/3dtiles:ro
      - ./nginx.conf:/etc/nginx/conf.d/default.conf:ro
    restart: unless-stopped
    environment:
      - TZ=Asia/Shanghai
```

### 启动

```bash
docker-compose up -d
```

---

## 📱 与前端集成

### 在Cesium中加载3D Tiles

```html
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>3D Tiles示例</title>
    <script src="https://cesium.com/downloads/cesiumjs/releases/1.108/Build/Cesium/Cesium.js"></script>
    <link href="https://cesium.com/downloads/cesiumjs/releases/1.108/Build/Cesium/Widgets/widgets.css" rel="stylesheet">
    <style>
        #cesiumContainer { width: 100%; height: 100vh; margin: 0; padding: 0; }
    </style>
</head>
<body>
    <div id="cesiumContainer"></div>
    
    <script>
        // 创建Cesium Viewer
        const viewer = new Cesium.Viewer('cesiumContainer', {
            terrainProvider: Cesium.createWorldTerrain(),
            baseLayerPicker: false
        });
        
        // 加载3D Tiles
        const tileset = viewer.scene.primitives.add(
            new Cesium.Cesium3DTileset({
                url: 'http://localhost/3dtiles/tileset.json',  // 您的3D Tiles URL
                maximumScreenSpaceError: 16,  // 屏幕空间误差
                maximumMemoryUsage: 512       // 最大内存使用（MB）
            })
        );
        
        // 加载完成后飞到模型位置
        tileset.readyPromise.then(function(tileset) {
            viewer.zoomTo(tileset, new Cesium.HeadingPitchRange(0.0, -0.5, tileset.boundingSphere.radius * 2.0));
        }).catch(function(error) {
            console.error('加载3D Tiles失败:', error);
        });
    </script>
</body>
</html>
```

---

### 在Leaflet中加载（使用leaflet.3dtiles插件）

```html
<!DOCTYPE html>
<html>
<head>
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    <script src="https://unpkg.com/three@0.152.0/build/three.min.js"></script>
    <script src="path/to/leaflet.3dtiles.js"></script>
    <style>
        #map { height: 100vh; }
    </style>
</head>
<body>
    <div id="map"></div>
    
    <script>
        const map = L.map('map').setView([25.5, 103.8], 16);
        
        // 添加底图
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png').addTo(map);
        
        // 加载3D Tiles
        const tiles3d = new L.TileLayer3D({
            url: 'http://localhost/3dtiles/tileset.json'
        }).addTo(map);
    </script>
</body>
</html>
```

---

## 🔐 安全配置

### 1. 启用HTTPS（生产环境必须）

```nginx
server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name tiles.yourdomain.com;
    
    # SSL证书配置
    ssl_certificate /etc/nginx/ssl/cert.pem;
    ssl_certificate_key /etc/nginx/ssl/key.pem;
    
    # SSL安全配置
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;
    ssl_prefer_server_ciphers on;
    
    # ... 其他配置 ...
}

# HTTP自动跳转HTTPS
server {
    listen 80;
    server_name tiles.yourdomain.com;
    return 301 https://$server_name$request_uri;
}
```

---

### 2. IP访问限制

```nginx
location /3dtiles/ {
    # 只允许特定IP访问
    allow 192.168.1.0/24;
    allow 10.0.0.0/8;
    deny all;
    
    # ... 其他配置 ...
}
```

---

### 3. 基础认证

```nginx
location /3dtiles/ {
    # 启用基础认证
    auth_basic "Restricted Access";
    auth_basic_user_file /etc/nginx/.htpasswd;
    
    # ... 其他配置 ...
}
```

创建密码文件：

```bash
# 安装htpasswd工具
sudo apt-get install apache2-utils

# 创建用户
sudo htpasswd -c /etc/nginx/.htpasswd username
```

---

## 📊 性能优化

### 1. 启用HTTP/2

```nginx
listen 443 ssl http2;
listen [::]:443 ssl http2;
```

---

### 2. 配置缓存

```nginx
# 在http块中配置
proxy_cache_path /var/cache/nginx/3dtiles levels=1:2 keys_zone=tiles_cache:100m max_size=10g inactive=30d use_temp_path=off;

server {
    location /3dtiles/ {
        proxy_cache tiles_cache;
        proxy_cache_valid 200 30d;
        proxy_cache_use_stale error timeout updating;
        add_header X-Cache-Status $upstream_cache_status;
        
        # ... 其他配置 ...
    }
}
```

---

### 3. 文件预压缩

```bash
# 预压缩JSON文件
find /data/3dtiles -name "*.json" -exec gzip -k {} \;

# Nginx配置
location ~ \.json$ {
    gzip_static on;
    # ... 其他配置 ...
}
```

---

## 🐛 常见问题排查

### Q1: 浏览器显示CORS错误？

**错误信息**：
```
Access to fetch at 'http://localhost/3dtiles/tileset.json' from origin 'http://127.0.0.1:3000' has been blocked by CORS policy
```

**解决方法**：
确保Nginx配置中添加了CORS头：

```nginx
add_header 'Access-Control-Allow-Origin' '*' always;
add_header 'Access-Control-Allow-Methods' 'GET, OPTIONS' always;
```

---

### Q2: 3D Tiles文件下载但无法解析？

**可能原因**：MIME类型不正确

**解决方法**：
```nginx
types {
    application/json json;
    application/octet-stream b3dm pnts i3dm cmpt;
}
```

---

### Q3: 大文件加载很慢？

**优化方案**：
1. 启用gzip压缩
2. 配置HTTP/2
3. 使用CDN
4. 优化3D Tiles层级结构（geometricError）

---

### Q4: Nginx无法启动？

**检查步骤**：

```bash
# 测试配置文件语法
nginx -t

# 查看错误日志
tail -f /var/log/nginx/error.log

# 检查端口是否被占用
netstat -tuln | grep :80
```

---

## 📦 完整示例项目结构

```
project/
├── 3dtiles/                    # 3D Tiles数据
│   ├── tileset.json
│   └── tiles/
│       ├── 0/
│       │   ├── 0.b3dm
│       │   └── ...
│       └── 1/
├── nginx/
│   ├── nginx.conf              # Nginx配置
│   └── ssl/                    # SSL证书（可选）
│       ├── cert.pem
│       └── key.pem
├── web/                        # 前端页面
│   ├── index.html
│   └── js/
│       └── app.js
├── docker-compose.yml          # Docker配置（可选）
└── README.md
```

---

## 🚀 快速启动脚本

### Linux

```bash
#!/bin/bash
# start_3dtiles_server.sh

# 设置变量
TILES_DIR="/data/3dtiles"
NGINX_CONF="/etc/nginx/sites-available/3dtiles.conf"

# 检查数据目录
if [ ! -d "$TILES_DIR" ]; then
    echo "❌ 错误：找不到3D Tiles数据目录: $TILES_DIR"
    exit 1
fi

# 检查tileset.json
if [ ! -f "$TILES_DIR/tileset.json" ]; then
    echo "❌ 错误：找不到tileset.json"
    exit 1
fi

# 测试Nginx配置
echo "🧪 测试Nginx配置..."
sudo nginx -t

if [ $? -ne 0 ]; then
    echo "❌ Nginx配置错误，请检查"
    exit 1
fi

# 重启Nginx
echo "🔄 重启Nginx..."
sudo systemctl restart nginx

if [ $? -eq 0 ]; then
    echo "✅ 3D Tiles服务启动成功！"
    echo "📍 访问地址：http://localhost/3dtiles/tileset.json"
else
    echo "❌ Nginx启动失败"
    exit 1
fi
```

---

### Windows

```batch
@echo off
REM start_3dtiles_server.bat

SET NGINX_PATH=C:\nginx
SET TILES_DIR=C:\nginx\html\3dtiles

echo 检查3D Tiles数据...
if not exist "%TILES_DIR%\tileset.json" (
    echo 错误：找不到tileset.json
    pause
    exit /b 1
)

echo 测试Nginx配置...
cd /d %NGINX_PATH%
nginx -t

if %errorlevel% neq 0 (
    echo Nginx配置错误
    pause
    exit /b 1
)

echo 重启Nginx...
nginx -s reload

echo.
echo 3D Tiles服务启动成功！
echo 访问地址：http://localhost/3dtiles/tileset.json
echo.
pause
```

---

## 💡 与当前项目集成建议

### 在管线可视化项目中添加3D建筑模型

修改 `pipeline_manager.html`，添加3D建筑图层：

```javascript
// 在initMap()函数中添加
function initMap() {
    map = L.map('map').setView([25.5, 103.8], 14);
    
    // 添加天地图底图
    const tdtKey = '您的密钥';
    L.tileLayer(`http://t{s}.tianditu.gov.cn/DataServer?T=vec_w&x={x}&y={y}&l={z}&tk=${tdtKey}`, {
        subdomains: ['0', '1', '2', '3', '4', '5', '6', '7']
    }).addTo(map);
    
    // 如果需要3D功能，考虑升级到Cesium
    // 或使用Leaflet.3DTiles插件
    
    // 加载管线数据...
    loadPipelines();
}
```

---

## 📞 技术支持资源

### 官方文档
- **3D Tiles规范**：https://github.com/CesiumGS/3d-tiles
- **Cesium文档**：https://cesium.com/docs/
- **Nginx文档**：https://nginx.org/en/docs/

### 工具推荐
- **Cesium ion**：3D Tiles托管和转换服务
- **FME**：数据转换工具（商业）
- **Obj23dTiles**：OBJ转3D Tiles
- **py3dtiles**：Python 3D Tiles工具库

---

## ✅ 配置清单

完成以下步骤，确保3D Tiles服务正常：

- [ ] 准备3D Tiles数据（tileset.json + tiles/）
- [ ] 配置Nginx（添加CORS、MIME类型）
- [ ] 测试Nginx配置（nginx -t）
- [ ] 重启Nginx服务
- [ ] 浏览器测试访问tileset.json
- [ ] 前端加载并显示3D模型
- [ ] 配置HTTPS（生产环境）
- [ ] 性能优化（gzip、HTTP/2、缓存）

---

**祝您部署成功！🎉**

