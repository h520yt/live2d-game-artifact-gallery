#!/usr/bin/env python3
"""将明日方舟插件注册到现有展示柜。不会提交 Git，也不会下载素材。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REGISTRY = ROOT / "gallery" / "plugins.json"
PLUGIN = ROOT / "games" / "arknights" / "viewer" / "manifest.json"
GALLERY_JS = ROOT / "gallery" / "app.js"


def main() -> int:
    if not (ROOT / "scripts" / "gallery.py").is_file():
        print("请先将压缩包内容解压到 live2d-game-artifact-gallery 仓库根目录。", file=sys.stderr)
        return 1
    if not PLUGIN.is_file() or not (PLUGIN.parent / "index.html").is_file():
        print("缺少 games/arknights 插件文件。", file=sys.stderr)
        return 1
    data = json.loads(REGISTRY.read_text(encoding="utf-8")) if REGISTRY.is_file() else {
        "schema_version": 1, "plugins": []
    }
    if data.get("schema_version") != 1 or not isinstance(data.get("plugins"), list):
        raise ValueError("gallery/plugins.json 的格式非预期，未修改")
    entries = [p for p in data["plugins"] if p.get("id") == "arknights"]
    if not entries:
        data["plugins"].append({"id": "arknights", "title": "明日方舟"})
        REGISTRY.parent.mkdir(parents=True, exist_ok=True)
        tmp = REGISTRY.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(REGISTRY)
        print("已注册明日方舟插件（仅本地文件；没有 Git 提交）。")
    else:
        print("明日方舟插件已注册，跳过重复添加。")
    # 统一目录只信任固定外部资源来源。白名单化明日方舟缩略图 URL，
    # 不为任何插件开放任意第三方封面链接。
    if GALLERY_JS.is_file():
        source = GALLERY_JS.read_text(encoding="utf-8")
        sentinel = "function safeArknightsThumbnailUrl(asset)"
        anchor = "  function makeElement(tag, className, text) {"
        old = "const remotePreview = safeBd2ThumbnailUrl(asset) || safeDestinyThumbnailUrl(asset);"
        new = "const remotePreview = safeBd2ThumbnailUrl(asset) || safeDestinyThumbnailUrl(asset) || safeArknightsThumbnailUrl(asset);"
        if sentinel not in source and anchor in source and old in source:
            helper = (
                "  function safeArknightsThumbnailUrl(asset) {\n"
                "    if (asset.game !== \"arknights\" || !/^ak_[a-f0-9]{20}$/.test(asset.source_id)) return null;\n"
                "    const url = asset.metadata?.thumbnail_url;\n"
                "    const prefix = \"https://raw.githubusercontent.com/yuanyan3060/ArknightsGameResource/main/\";\n"
                "    if (typeof url !== \"string\" || !url.startsWith(prefix)) return null;\n"
                "    const path = url.slice(prefix.length);\n"
                "    return /^(portrait|skin)\\/[a-zA-Z0-9_%.+-]+\\.png$/.test(path) ? url : null;\n"
                "  }\n\n"
            )
            source = source.replace(anchor, helper + anchor, 1).replace(old, new, 1)
            backup = GALLERY_JS.with_suffix(".js.arknights.bak")
            if not backup.exists():
                backup.write_text(GALLERY_JS.read_text(encoding="utf-8"), encoding="utf-8")
            GALLERY_JS.write_text(source, encoding="utf-8")
            print("已添加统一目录的明日方舟安全缩略图白名单。")
        elif sentinel in source:
            print("统一目录的明日方舟封面适配已存在，跳过。")
        else:
            print("[提醒] 当前 gallery/app.js 版本无法自动添加远程缩略图白名单；其余插件功能不受影响。")
    print("下一步：python games/arknights/scripts/sync.py index")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
