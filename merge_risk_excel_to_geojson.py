#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从 Excel 读取 id 与风险等级，更新 GeoJSON/JSON 中的要素：
- Excel 需包含表头：id、风险等级
- 为匹配到的 feature.properties 添加字段：
  - “风险等级” : 原始文本（重大/较大/一般/低）
  - "risk_level": 数字映射（重大-1，较大-2，一般-3，低-4）
运行方式：直接修改下方配置后执行，无需命令行参数。
"""

import json
import sys
from pathlib import Path

try:
    import pandas as pd  # type: ignore
except ImportError:
    pd = None


# === 用户可配置区域（修改这里即可） ===
INPUT_EXCEL = "产品经理提供风险评估excel.xlsx"
INPUT_JSON = "马龙区供水_with_id.json"
# 输出路径；为 None 时自动在输入名后加 -with-risk
OUTPUT_JSON = None
# Excel 中的列名
EXCEL_ID_COL = "id"
EXCEL_RISK_TEXT_COL = "风险等级"
# 风险等级映射
RISK_TEXT_TO_NUM = {"重大": 1, "较大": 2, "一般": 3, "低": 4}
# === 配置结束 ===


def load_risk_mapping(excel_path: Path) -> dict[str, tuple[str, int | None]]:
    if pd is None:
        raise ImportError("需要 pandas，请先安装：pip install pandas")
    df = pd.read_excel(excel_path, dtype=str)
    if EXCEL_ID_COL not in df.columns or EXCEL_RISK_TEXT_COL not in df.columns:
        raise ValueError(
            f"Excel 缺少必要列：{EXCEL_ID_COL} 或 {EXCEL_RISK_TEXT_COL}"
        )

    mapping: dict[str, tuple[str, int | None]] = {}
    for _, row in df.iterrows():
        raw_id = str(row[EXCEL_ID_COL]).strip()
        risk_text = str(row[EXCEL_RISK_TEXT_COL]).strip()
        risk_num = RISK_TEXT_TO_NUM.get(risk_text)
        mapping[raw_id] = (risk_text, risk_num)
    return mapping


def apply_risk_to_geojson(data: dict, mapping: dict[str, tuple[str, int | None]]):
    matched = 0
    unmatched = 0

    features = data.get("features", [])
    if not isinstance(features, list):
        return matched, unmatched

    for feature in features:
        fid = str(feature.get("id", "")).strip()
        props = feature.get("properties", {})
        if not isinstance(props, dict):
            continue
        # 若 feature.id 缺失，可尝试 properties.id
        if not fid and "id" in props:
            fid = str(props["id"]).strip()

        if fid and fid in mapping:
            risk_text, risk_num = mapping[fid]
            props["风险等级"] = risk_text
            if risk_num is not None:
                props["risk_level"] = risk_num
            feature["properties"] = props
            matched += 1
        else:
            unmatched += 1

    return matched, unmatched


def main():
    input_excel = Path(INPUT_EXCEL)
    input_json = Path(INPUT_JSON)
    output_json = (
        Path(OUTPUT_JSON)
        if OUTPUT_JSON
        else input_json.with_stem(input_json.stem + "-with-risk")
    )

    if not input_excel.exists():
        print(f"找不到 Excel: {input_excel}")
        sys.exit(1)
    if not input_json.exists():
        print(f"找不到 JSON/GeoJSON: {input_json}")
        sys.exit(1)

    mapping = load_risk_mapping(input_excel)
    print(f"已读取风险映射 {len(mapping)} 条记录")

    with input_json.open("r", encoding="utf-8") as f:
        data = json.load(f)

    matched, unmatched = apply_risk_to_geojson(data, mapping)

    with output_json.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"已写出文件: {output_json}")
    print(f"- 成功匹配并写入风险等级: {matched}")
    print(f"- 未匹配到 Excel 的要素: {unmatched}")


if __name__ == "__main__":
    main()

