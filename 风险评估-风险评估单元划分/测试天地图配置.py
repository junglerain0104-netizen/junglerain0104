#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
天地图配置测试工具
验证密钥是否有效，底图是否可访问
"""

import re
from pathlib import Path
import urllib.request
import urllib.error
import json

# HTML文件路径
HTML_FILES = [
    Path(__file__).parent / "可视化页面交互/interactive_visualization.html",
    Path(__file__).parent / "可视化页面交互2.0/pipeline_manager.html"
]


def get_key_from_html(html_file):
    """从HTML文件中提取密钥"""
    try:
        with open(html_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        match = re.search(r"const\s+tdtKey\s*=\s*['\"]([^'\"]+)['\"]", content)
        if match:
            return match.group(1)
        return None
    except:
        return None


def test_tianditu_key(key):
    """测试天地图密钥是否有效"""
    # 构造一个测试URL（请求北京天安门附近的一个瓦片）
    test_url = f"http://t0.tianditu.gov.cn/DataServer?T=vec_w&x=6761&y=3103&l=13&tk={key}"
    
    try:
        # 设置超时为5秒
        with urllib.request.urlopen(test_url, timeout=5) as response:
            status_code = response.getcode()
            
            if status_code == 200:
                return True, "密钥有效"
            else:
                return False, f"HTTP {status_code}"
    
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return False, "密钥无效或已过期（401 Unauthorized）"
        elif e.code == 403:
            return False, "密钥被禁用或配额不足（403 Forbidden）"
        else:
            return False, f"HTTP错误 {e.code}"
    
    except urllib.error.URLError as e:
        return False, f"网络错误：{e.reason}"
    
    except Exception as e:
        return False, f"未知错误：{str(e)}"


def test_tianditu_service():
    """测试天地图服务是否可访问"""
    test_url = "http://api.tianditu.gov.cn/v4/image"
    
    try:
        with urllib.request.urlopen(test_url, timeout=5) as response:
            return response.getcode() == 200
    except:
        return False


def main():
    print("=" * 70)
    print("🧪 天地图配置测试工具")
    print("=" * 70)
    
    # 1. 测试天地图服务可用性
    print("\n[1/3] 测试天地图服务...")
    if test_tianditu_service():
        print("   ✅ 天地图服务正常，可以访问")
    else:
        print("   ⚠️  天地图服务访问失败")
        print("   可能原因：网络问题或防火墙限制")
        print("   建议：检查网络连接或更换网络环境")
    
    # 2. 检查HTML文件
    print("\n[2/3] 检查HTML文件配置...")
    keys_found = {}
    for html_file in HTML_FILES:
        if not html_file.exists():
            print(f"   ❌ 文件不存在：{html_file}")
            continue
        
        key = get_key_from_html(html_file)
        if key:
            keys_found[html_file] = key
            print(f"   ✅ {html_file.parent.name}/{html_file.name}")
            print(f"      密钥：{key[:8]}...{key[-8:]}")
        else:
            print(f"   ❌ {html_file.parent.name}/{html_file.name}")
            print(f"      未找到密钥配置")
    
    if not keys_found:
        print("\n❌ 未找到任何有效的密钥配置")
        print("   请先运行 python 配置天地图密钥.py")
        return
    
    # 3. 测试密钥有效性
    print("\n[3/3] 测试密钥有效性...")
    print("   正在验证密钥（可能需要几秒）...")
    
    tested_keys = {}
    for html_file, key in keys_found.items():
        if key in tested_keys:
            # 已经测试过这个密钥
            is_valid, message = tested_keys[key]
        else:
            # 首次测试这个密钥
            is_valid, message = test_tianditu_key(key)
            tested_keys[key] = (is_valid, message)
        
        print(f"\n   文件：{html_file.name}")
        print(f"   密钥：{key[:8]}...{key[-8:]}")
        if is_valid:
            print(f"   状态：✅ {message}")
        else:
            print(f"   状态：❌ {message}")
    
    # 4. 总结
    print("\n" + "=" * 70)
    all_valid = all(tested_keys[key][0] for key in tested_keys)
    
    if all_valid:
        print("✅ 所有测试通过！天地图配置正常")
        print("\n下一步：")
        print("   1. 启动服务器：")
        print("      python interactive_server.py")
        print("      或")
        print("      python pipeline_manager_server.py")
        print("   2. 访问对应的网址")
        print("   3. 检查地图是否正常显示")
    else:
        print("⚠️  发现问题，请根据上述提示进行修复")
        print("\n常见解决方案：")
        print("   1. 密钥无效：")
        print("      - 访问 https://console.tianditu.gov.cn/ 检查密钥状态")
        print("      - 确认应用类型为"浏览器端"")
        print("      - 重新创建应用和密钥")
        print("   2. 配额不足：")
        print("      - 登录天地图控制台查看配额使用情况")
        print("      - 等待配额恢复（次日0点）")
        print("      - 或申请提额")
        print("   3. 网络问题：")
        print("      - 检查网络连接")
        print("      - 尝试更换网络环境")
    
    print("=" * 70)
    
    # 5. 提供详细信息
    print("\n💡 更多帮助：")
    print("   - 查看《天地图密钥申请指南.md》了解详细配置步骤")
    print("   - 查看《天地图底图使用说明.md》了解使用方法")
    print("   - 运行 python 配置天地图密钥.py 配置新密钥")


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️  用户取消测试")
    except Exception as e:
        print(f"\n\n❌ 测试过程发生错误：{e}")
        import traceback
        traceback.print_exc()


