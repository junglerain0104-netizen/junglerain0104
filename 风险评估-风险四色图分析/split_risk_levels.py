#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
汇总多个 GeoJSON/JSON，按风险等级拆分输出：
- 输入：多个含 risk_level（1/2/3/4）或 风险等级（重大/较大/一般/低）的文件
- 输出：
  - 汇总后的 all_risk.json / all_risk.shp（如安装了 geopandas）
  - 4 份分级：重大/较大/一般/低 的 json 与 shp
运行方式：修改下方配置后直接执行。
"""

import json
import sys
from pathlib import Path
from typing import Any

try:
    import geopandas as gpd  # type: ignore
except ImportError:
    gpd = None

# === 用户可配置区域（修改这里即可） ===
# 输入文件列表（GeoJSON/JSON）
INPUT_FILES = [
    "麒麟区供水_with_id-with-risk.json",
    "马龙区供水_with_id-with-risk.json",
    "经开区供水_with_id-with-risk.json",
    "沾益区供水_合并后-with_id-with-risk.json",
]
# 输出目录
OUTPUT_DIR = Path("outputs_risk_split")
# 风险字段名（优先用 risk_level 数字；若不存在则用风险等级 文本再映射）
RISK_NUM_FIELD = "risk_level"
RISK_TEXT_FIELD = "风险等级"
# 文本到数字映射
RISK_TEXT_TO_NUM = {"重大": 1, "较大": 2, "一般": 3, "低": 4}
# 数字到文本映射（用于输出文件名）
RISK_NUM_TO_TEXT = {1: "重大", 2: "较大", 3: "一般", 4: "低"}
# 可选：强制指定输出 CRS（如 4326）。None 表示尝试自动读取或不写 CRS。
OUTPUT_CRS_EPSG = None
# === 配置结束 ===


def normalize_risk(props: dict[str, Any]) -> int | None:
    if RISK_NUM_FIELD in props:
        try:
            return int(props[RISK_NUM_FIELD])
        except Exception:
            pass
    if RISK_TEXT_FIELD in props:
        txt = str(props[RISK_TEXT_FIELD]).strip()
        return RISK_TEXT_TO_NUM.get(txt)
    return None


def load_features(file_path: Path) -> list[dict[str, Any]]:
    with file_path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    feats = data.get("features", [])
    if not isinstance(feats, list):
        return []
    # 返回特征和可能的 crs 信息
    crs = None
    if isinstance(data.get("crs"), dict):
        # GeoJSON 常见格式：{"type": "name", "properties": {"name": "EPSG:4326"}}
        name = data["crs"].get("properties", {}).get("name")
        if isinstance(name, str) and name.upper().startswith("EPSG:"):
            try:
                crs = int(name.split(":")[1])
            except Exception:
                crs = None
    return feats, crs


def save_geojson(features: list[dict[str, Any]], path: Path):
    gj = {"type": "FeatureCollection", "features": features}
    with path.open("w", encoding="utf-8") as f:
        json.dump(gj, f, ensure_ascii=False, indent=2)


def save_shp(features: list[dict[str, Any]], path: Path, crs_epsg: int | None):
    if gpd is None:
        print(f"[警告] 未安装 geopandas，跳过生成 SHP: {path}")
        return
    if not features:
        print(f"[提示] 空数据，跳过生成 SHP: {path}")
        return
    gdf = gpd.GeoDataFrame.from_features(features, crs=crs_epsg)
    path.parent.mkdir(parents=True, exist_ok=True)
    gdf.to_file(path, driver="ESRI Shapefile", encoding="utf-8")


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    all_features: list[dict[str, Any]] = []
    per_level: dict[int, list[dict[str, Any]]] = {1: [], 2: [], 3: [], 4: []}

    # 读取并分类
    detected_crs = None

    for file in INPUT_FILES:
        p = Path(file)
        if not p.exists():
            print(f"[警告] 找不到文件，跳过: {p}")
            continue
        feats, crs = load_features(p)
        if crs and detected_crs is None:
            detected_crs = crs
        print(f"读取 {p} 条数: {len(feats)}，检测到 CRS: {crs or '未提供'}")
        for feat in feats:
            props = feat.get("properties", {})
            if not isinstance(props, dict):
                continue
            risk_num = normalize_risk(props)
            if risk_num in per_level:
                per_level[risk_num].append(feat)
            else:
                # 风险缺失或非法，归入汇总但不分级
                pass
            all_features.append(feat)

    # 选择输出 CRS：优先用户配置，否则使用检测到的首个
    output_crs = OUTPUT_CRS_EPSG or detected_crs
    if output_crs is None:
        print("[提示] 未指定 CRS，输出 SHP 将无坐标系定义（请在脚本顶部设置 OUTPUT_CRS_EPSG）")

    # 汇总输出
    save_geojson(all_features, OUTPUT_DIR / "all_risk.json")
    save_shp(all_features, OUTPUT_DIR / "all_risk.shp", output_crs)
    print(f"已输出汇总：{OUTPUT_DIR / 'all_risk.json'}")

    # 分级输出
    for risk_num, feats in per_level.items():
        label = RISK_NUM_TO_TEXT.get(risk_num, str(risk_num))
        base = OUTPUT_DIR / f"risk_{risk_num}_{label}"
        save_geojson(feats, base.with_suffix(".json"))
        save_shp(feats, base.with_suffix(".shp"), output_crs)
        print(f"已输出 {label} ({risk_num})：{len(feats)} 条 -> {base}.json/.shp")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[错误] {exc}")
        sys.exit(1)

