#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
天地图密钥配置工具
快速替换HTML文件中的天地图密钥
"""

import re
from pathlib import Path

# HTML文件路径
HTML_FILES = [
    Path(__file__).parent / "可视化页面交互/interactive_visualization.html",
    Path(__file__).parent / "可视化页面交互2.0/pipeline_manager.html"
]

# 当前使用的示例密钥
EXAMPLE_KEY = "4c9f345930fbb9654d47342f8f84cf13"


def check_html_files():
    """检查HTML文件是否存在"""
    missing_files = []
    for file_path in HTML_FILES:
        if not file_path.exists():
            missing_files.append(file_path)
    
    if missing_files:
        print("\n❌ 错误：以下HTML文件不存在：")
        for file_path in missing_files:
            print(f"   - {file_path}")
        return False
    
    return True


def get_current_key(html_file):
    """从HTML文件中获取当前的密钥"""
    try:
        with open(html_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 匹配 const tdtKey = '...';
        match = re.search(r"const\s+tdtKey\s*=\s*['\"]([^'\"]+)['\"]", content)
        if match:
            return match.group(1)
        else:
            return None
    except Exception as e:
        print(f"   读取失败：{e}")
        return None


def replace_key_in_file(html_file, new_key):
    """替换HTML文件中的密钥"""
    try:
        with open(html_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 替换密钥
        pattern = r"(const\s+tdtKey\s*=\s*['\"])([^'\"]+)(['\"])"
        new_content = re.sub(pattern, rf"\g<1>{new_key}\g<3>", content)
        
        # 写回文件
        with open(html_file, 'w', encoding='utf-8') as f:
            f.write(new_content)
        
        return True
    except Exception as e:
        print(f"   替换失败：{e}")
        return False


def main():
    print("=" * 70)
    print("🗺️  天地图密钥配置工具")
    print("=" * 70)
    
    # 1. 检查文件
    print("\n[1/4] 检查HTML文件...")
    if not check_html_files():
        return
    print("   ✓ 所有HTML文件存在")
    
    # 2. 显示当前密钥
    print("\n[2/4] 当前密钥状态：")
    for i, html_file in enumerate(HTML_FILES, 1):
        current_key = get_current_key(html_file)
        if current_key:
            if current_key == EXAMPLE_KEY:
                status = "⚠️  使用示例密钥"
            else:
                status = "✓ 已配置自定义密钥"
            
            print(f"   文件{i}: {html_file.parent.name}/{html_file.name}")
            print(f"          当前密钥: {current_key[:8]}...{current_key[-8:]}")
            print(f"          状态: {status}")
        else:
            print(f"   文件{i}: {html_file.parent.name}/{html_file.name}")
            print(f"          ❌ 未找到密钥配置")
    
    # 3. 询问是否替换
    print("\n[3/4] 配置新密钥")
    print("\n💡 提示：")
    print("   - 如果您已有天地图密钥，请输入")
    print("   - 如果还没有，请访问 https://console.tianditu.gov.cn/ 申请")
    print("   - 详细申请步骤请查看《天地图密钥申请指南.md》")
    print("   - 直接回车跳过，保持当前密钥")
    
    new_key = input("\n请输入您的天地图密钥（或直接回车跳过）: ").strip()
    
    if not new_key:
        print("\n⚠️  未输入密钥，保持原配置不变")
        print("\n提示：")
        print("   - 示例密钥可能有配额限制")
        print("   - 建议申请自己的密钥以保证长期稳定使用")
        return
    
    # 验证密钥格式（天地图密钥通常是32位字符）
    if len(new_key) < 20:
        print("\n❌ 错误：密钥长度太短，请检查是否完整复制")
        return
    
    # 4. 替换密钥
    print(f"\n[4/4] 正在替换密钥...")
    success_count = 0
    for i, html_file in enumerate(HTML_FILES, 1):
        print(f"\n   文件{i}: {html_file.name}")
        if replace_key_in_file(html_file, new_key):
            print(f"      ✓ 替换成功")
            success_count += 1
        else:
            print(f"      ❌ 替换失败")
    
    # 5. 总结
    print("\n" + "=" * 70)
    if success_count == len(HTML_FILES):
        print("✅ 所有文件配置成功！")
        print("\n下一步：")
        print("   1. 重启服务器：")
        print("      python interactive_server.py")
        print("      或")
        print("      python pipeline_manager_server.py")
        print("   2. 刷新浏览器（Ctrl + F5）")
        print("   3. 检查地图是否正常显示")
    else:
        print(f"⚠️  部分文件配置失败（成功: {success_count}/{len(HTML_FILES)}）")
        print("   请手动检查HTML文件")
    print("=" * 70)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️  用户取消操作")
    except Exception as e:
        print(f"\n\n❌ 发生错误：{e}")
        import traceback
        traceback.print_exc()


