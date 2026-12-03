#!/usr/bin/env python3
"""明日方舟静态/动态资源同步器（标准库，无第三方依赖）。

从公开社区索引定位真实资源，版权图像仅保存到本机 data 目录。
清单索引与实际安装状态分开，不使用模型图集碎片冒充完整立绘。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

GAME = Path(__file__).resolve().parents[1]
CACHE = GAME / "data" / "_source_cache"
DATA = GAME / "data"
MANIFEST = GAME / "viewer" / "manifest.json"
RUNTIME = GAME / "vendor" / "spine-webgl.js"
STATIC_REPO = "yuanyan3060/ArknightsGameResource"
DYNAMIC_REPO = "arkpedia/arkpedia-l2d-assets"
RAW_STATIC = "https://raw.githubusercontent.com/" + STATIC_REPO + "/main/"
RAW_DYNAMIC = "https://raw.githubusercontent.com/" + DYNAMIC_REPO + "/main/"
API_ROOT = "https://api.github.com/repos/" + STATIC_REPO + "/git/trees/"
RUNTIME_URL = "https://raw.githubusercontent.com/SHUAXINDIARY/ArknightsLive2d-Web/main/assets/js/spine-webgl.js"
VALID_ID = re.compile(r"^char_[A-Za-z0-9_@+#^.-]{1,120}$")
USER_AGENT = "Personal-Arknights-Gallery/1.0"


def fetch_bytes(url: str, attempts: int = 3) -> bytes:
    """请求公开资源，避免无限重试；故障保留原有本地文件。"""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                              "Accept": "application/vnd.github+json"})
    error = None
    for n in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=75) as response:
                return response.read()
        except (OSError, urllib.error.HTTPError, TimeoutError) as exc:
            error = exc
            if isinstance(exc, urllib.error.HTTPError) and exc.code in (400, 401, 403, 404):
                break
            if n + 1 < attempts:
                time.sleep(1 + n)
    raise RuntimeError(f"下载失败：{url}：{error}")


def json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def atomic_bytes(path: Path, content: bytes) -> None:
    """临时文件完整落盘后替换，避免中途损坏原件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".ak-", suffix=".tmp", delete=False) as out:
            tmp = Path(out.name)
            out.write(content)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def cached_json(name: str, url: str, refresh: bool) -> dict:
    path = CACHE / name
    if path.is_file() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    payload = json.loads(fetch_bytes(url))
    if not isinstance(payload, dict):
        raise ValueError(f"远端数据格式不正确：{url}")
    atomic_bytes(path, json_bytes(payload))
    return payload


def tree_names(folder: str, refresh: bool) -> set[str]:
    """读取文件夹专属 Git Tree，规避 contents API 1000 项截断。"""
    key = f"tree_{folder}.json"
    path = CACHE / key
    if path.is_file() and not refresh:
        payload = json.loads(path.read_text(encoding="utf-8"))
    else:
        root_tree = json.loads(fetch_bytes(API_ROOT + "main"))
        matches = [node for node in root_tree.get("tree", [])
                   if node.get("path") == folder and node.get("type") == "tree"]
        if not matches:
            raise ValueError(f"静态素材仓库缺少 {folder} 目录")
        payload = json.loads(fetch_bytes(API_ROOT + matches[0]["sha"]))
        if payload.get("truncated"):
            raise RuntimeError(f"远端 {folder} Git Tree 返回截断结果，拒绝生成不完整资源清单")
        atomic_bytes(path, json_bytes(payload))
    return {item["path"] for item in payload.get("tree", [])
            if item.get("type") == "blob" and isinstance(item.get("path"), str)}


def sources(refresh: bool = False) -> tuple[dict, dict, set[str], set[str], dict]:
    skin_table = cached_json("skin_table.json", RAW_STATIC + "gamedata/excel/skin_table.json", refresh)
    chars = cached_json("character_table.json", RAW_STATIC + "gamedata/excel/character_table.json", refresh)
    skins = tree_names("skin", refresh)
    portraits = tree_names("portrait", refresh)
    dynamic = cached_json("dyn_manifest.json", RAW_DYNAMIC + "manifest.json", refresh)
    if not isinstance(skin_table.get("charSkins"), dict) or not isinstance(dynamic.get("models"), dict):
        raise ValueError("远端 skin_table 或动态模型索引格式已变更")
    return skin_table["charSkins"], chars, skins, portraits, dynamic["models"]


def asset_key(skin_id: str) -> str:
    return "ak_" + hashlib.sha256(skin_id.encode("utf-8")).hexdigest()[:20]


def safe_source_url(base: str, path: str) -> str:
    """必须编码路径中的 #/+，不能让浏览器将它们解释为 URL fragment。"""
    return base + urllib.parse.quote(path, safe="/")


def detect_art_file(portrait: str, skins: set[str]) -> str | None:
    candidates = (portrait + "b.png", portrait + "+b.png", portrait + "_b.png")
    return next((f for f in candidates if f in skins), None)


def normalized_entries(skin_records: dict, chars: dict, skins: set[str],
                       portraits: set[str], dynamic: dict) -> list[dict]:
    """每套 skinId 一张卡片，静态原画和动态模型共享皮肤条目。"""
    result = []
    keys = set(skin_records) | {sid for sid in dynamic if "^sp_dyn" not in sid}
    for skin_id in sorted(keys):
        if not VALID_ID.fullmatch(skin_id):
            continue
        info = skin_records.get(skin_id) or {}
        if not isinstance(info, dict):
            continue
        portrait = info.get("portraitId") or ""
        if not isinstance(portrait, str):
            portrait = ""
        image = detect_art_file(portrait, skins) if portrait else None
        thumb_name = portrait + ".png" if portrait + ".png" in portraits else None
        model_source = dynamic.get(skin_id)
        if not image and not model_source:
            continue  # 不把只存在于游戏表、没有来源的皮肤虚报成可收录
        sid = asset_key(skin_id)
        char_id = info.get("charId") or skin_id.split("@")[0].split("#")[0]
        character = chars.get(char_id) or {}
        if not isinstance(character, dict):
            character = {}
        display = info.get("displaySkin") or {}
        if not isinstance(display, dict):
            display = {}
        char_name = character.get("name") or display.get("modelName") or char_id
        if "@" in skin_id:
            kind = "时装"
            outfit = display.get("skinName") or display.get("skinGroupName") or "时装"
        elif skin_id.endswith("#2"):
            kind, outfit = "精二", "精二立绘"
        else:
            kind, outfit = "初始", "初始立绘"
        art_rel = f"../data/artworks/{sid}.png" if image else None
        thumb_rel = f"../data/thumbnails/{sid}.png" if thumb_name else None
        model_rel = f"../data/models/{sid}/model.json" if model_source else None
        local_art = GAME / "data" / "artworks" / f"{sid}.png"
        local_thumb = GAME / "data" / "thumbnails" / f"{sid}.png"
        local_model = GAME / "data" / "models" / sid / "model.json"
        art_ready = bool(image and valid_file(local_art, "png"))
        thumb_ready = bool(thumb_name and valid_file(local_thumb, "png"))
        model_ready = False
        model_parts = []
        animations = []
        if model_source and local_model.is_file():
            try:
                meta = json.loads(local_model.read_text(encoding="utf-8"))
                parts = required_model_files(meta)
                model_ready = all((local_model.parent / file).is_file() for file in parts)
                model_parts = [f"../data/models/{sid}/{f}" for f in parts]
                animations = list((meta.get("animations") or {}).keys())
            except (ValueError, TypeError, OSError):
                model_ready = False
        required = []
        if image:
            required.append(art_rel)
        if model_source:
            required.append(model_rel)
            required.extend(model_parts)
        tags = [kind]
        if model_source:
            tags.append("动态立绘")
        group = display.get("skinGroupName")
        if isinstance(group, str) and group.strip() and kind == "时装":
            tags.append(group.strip())
        rarity = character.get("rarity")
        if isinstance(rarity, str) and rarity.startswith("TIER_"):
            stars = rarity.removeprefix("TIER_")
            if stars.isdigit() and 1 <= int(stars) <= 6:
                tags.append(stars + "星")
        preview_url = safe_source_url(RAW_STATIC, "portrait/" + thumb_name) if thumb_name else (
            safe_source_url(RAW_STATIC, "skin/" + image) if image else None)
        result.append({
            "id": sid,
            "title": f"{char_name} · {outfit}",
            "renderer": "spine" if model_source else "static",
            "roles": {"artwork": [art_rel] if art_rel else [],
                      "model": [model_rel] if model_rel else []},
            "preview": art_rel if art_ready else (thumb_rel if thumb_ready else None),
            "tags": tags,
            "required_files": required,
            "optional_files": [thumb_rel] if thumb_rel else [],
            "metadata": {
                "character": char_name,
                "skin_id": skin_id,
                "type": kind,
                "skin_group": group,
                "static_source": safe_source_url(RAW_STATIC, "skin/" + image) if image else None,
                "thumbnail_url": preview_url,
                "thumbnail_source": safe_source_url(RAW_STATIC, "portrait/" + thumb_name) if thumb_name else None,
                "model_source": safe_source_url(RAW_DYNAMIC, model_source) if model_source else None,
                "spine_version": "3.8" if model_source else None,
                "art_installed": art_ready,
                "model_installed": model_ready,
                "animations": animations,
            },
        })
    # 动态资源优先显示；其余按中文名称排序
    result.sort(key=lambda a: (not bool(a["metadata"]["model_source"]), a["title"], a["id"]))
    return result


def valid_file(path: Path, fmt: str) -> bool:
    try:
        if not path.is_file() or path.stat().st_size < 24:
            return False
        with path.open("rb") as source:
            signature = source.read(24)
        if fmt == "png":
            return (signature[:8] == b"\x89PNG\r\n\x1a\n" and
                    int.from_bytes(signature[16:20], "big") > 0 and
                    int.from_bytes(signature[20:24], "big") > 0)
        if fmt == "webp":
            return signature[:4] == b"RIFF" and signature[8:12] == b"WEBP"
        return True
    except OSError:
        return False


def required_model_files(meta: dict) -> list[str]:
    """仅信任模型清单中的纯文件名，拒绝路径穿越。"""
    parts = [meta.get("skeleton", {}).get("file"), meta.get("atlas", {}).get("file")]
    parts.extend(t.get("file") for t in (meta.get("textures") or []) if isinstance(t, dict))
    if any(not isinstance(v, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]+", v)
           or v in (".", "..") for v in parts):
        raise ValueError("模型文件名非法，拒绝下载")
    return parts


def download(path: Path, url: str, kind: str, sha256: str | None = None) -> bool:
    if path.is_file():
        if sha256:
            if hashlib.sha256(path.read_bytes()).hexdigest() == sha256:
                return False
        elif valid_file(path, kind):
            return False
    data = fetch_bytes(url)
    if kind == "png" and (len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n"):
        raise ValueError(f"源站不是 PNG 图片：{url}")
    if kind == "webp" and (len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WEBP"):
        raise ValueError(f"源站不是 WebP 图片：{url}")
    if sha256 and hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError(f"文件 SHA256 与源记录不一致：{url}")
    atomic_bytes(path, data)
    return True


def install_static(asset: dict) -> None:
    meta = asset["metadata"]
    sid = asset["id"]
    if not meta["static_source"]:
        raise ValueError("未发现完整原画来源")
    art = DATA / "artworks" / (sid + ".png")
    changed = download(art, meta["static_source"], "png")
    print(f"  {'下载' if changed else '缓存'} 角色原画：{art.name}")
    if meta["thumbnail_source"]:
        try:
            thumb = DATA / "thumbnails" / (sid + ".png")
            download(thumb, meta["thumbnail_source"], "png")
        except (RuntimeError, ValueError) as exc:
            print(f"  [提醒] 缩略图下载失败，但完整原画已保留：{exc}")


def install_runtime() -> None:
    if RUNTIME.is_file() and RUNTIME.stat().st_size > 400_000:
        return
    print("下载独立 Spine 3.8 WebGL 运行时（第三方来源）…")
    source = fetch_bytes(RUNTIME_URL)
    if len(source) < 400_000 or b"spine" not in source.lower():
        raise ValueError("Spine 运行时文件疑似异常，拒绝安装")
    atomic_bytes(RUNTIME, source)


def install_dynamic(asset: dict) -> None:
    meta = asset["metadata"]
    model_source = meta["model_source"]
    if not model_source:
        raise ValueError("该皮肤没有可安装的动态模型来源")
    target = DATA / "models" / asset["id"]
    model_json = target / "model.json"
    metadata_raw = fetch_bytes(model_source)
    model = json.loads(metadata_raw)
    if model.get("spineVersion", "").split(".")[0:2] != ["3", "8"]:
        raise ValueError(f"当前仅支持 Spine 3.8，实测资源版本：{model.get('spineVersion')}")
    paths = required_model_files(model)
    specs = [model["skeleton"], model["atlas"], *(model.get("textures") or [])]
    base_url = model_source.rsplit("/", 1)[0] + "/"
    for filename, record in zip(paths, specs):
        file_url = safe_source_url(base_url, filename)
        destination = target / filename
        kind = "webp" if filename.endswith(".webp") else "plain"
        changed = download(destination, file_url, kind, record.get("sha256"))
        print(f"    {'下载' if changed else '缓存'} {filename}")
    atomic_bytes(model_json, metadata_raw)
    print(f"  动态模型就绪：{meta['skin_id']}")


def write_manifest(items: list[dict]) -> None:
    atomic_bytes(MANIFEST, json_bytes({"schema_version": 1, "assets": items}))


def select(items: list[dict], keyword: str, limit: int, all_items: bool, kind: str) -> list[dict]:
    result = []
    query = keyword.casefold().strip()
    for asset in items:
        meta = asset["metadata"]
        if not meta[f"{kind}_source"]:
            continue
        hay = " ".join([asset["title"], meta["skin_id"], str(meta["skin_group"])]).casefold()
        if query and query not in hay:
            continue
        result.append(asset)
    return result if all_items else result[:limit]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="明日方舟原画、精二、皮肤及 Spine 动态资源增量同步")
    subs = parser.add_subparsers(dest="command", required=True)
    index = subs.add_parser("index", help="只更新角色及皮肤元数据和统一资源清单")
    index.add_argument("--refresh", action="store_true", help="重新拉取远端索引")
    for name in ("static", "dynamic"):
        p = subs.add_parser(name, help="增量下载真实资源，默认只下载符合条件的前 5 个")
        p.add_argument("--only", default="", help="匹配角色中文名、皮肤名或游戏皮肤 ID")
        p.add_argument("--limit", type=int, default=5, help="单次最多下载多少套，默认 5")
        p.add_argument("--all", action="store_true", help="显式下载全部匹配的资源（容量可能很大）")
        p.add_argument("--refresh", action="store_true", help="重新拉取远端索引")
    subs.add_parser("runtime-only", help="单独安装 Spine 3.8 运行时")
    args = parser.parse_args(argv)
    if args.command == "runtime-only":
        install_runtime()
        print("Spine 3.8 运行时已就绪")
        return 0
    if args.command != "index" and args.limit < 1:
        parser.error("--limit 必须为正整数")

    records = sources(args.refresh)
    items = normalized_entries(*records)
    if args.command == "index":
        write_manifest(items)
        num_dyn = sum(bool(a["metadata"]["model_source"]) for a in items)
        print(f"已建立明日方舟资源目录：{len(items)} 套；其中动态候选 {num_dyn} 套。")
        print("这只是远端资源索引，并不代表所有素材已安装。")
        return 0

    kind = "static" if args.command == "static" else "model"
    chosen = select(items, args.only, args.limit, args.all, kind)
    if not chosen:
        print("没有找到可下载的匹配资源。")
        write_manifest(items)
        return 0
    if args.command == "dynamic":
        install_runtime()
    print(f"准备安装 {len(chosen)} 套资源，已经存在且校验通过的文件将跳过。")
    failure = 0
    for idx, asset in enumerate(chosen, 1):
        print(f"[{idx}/{len(chosen)}] {asset['title']}")
        try:
            if args.command == "static":
                install_static(asset)
            else:
                install_dynamic(asset)
        except (RuntimeError, ValueError, OSError, json.JSONDecodeError) as exc:
            failure += 1
            print(f"  [失败] {exc}")
    # 根据磁盘实际资源重新生成清单，索引不会把失败下载记为完成。
    items = normalized_entries(*records)
    write_manifest(items)
    print(f"完成：成功 {len(chosen)-failure}，失败 {failure}。重新启动 gallery.py serve 刷新统一目录。")
    return 1 if failure else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, ValueError, OSError, json.JSONDecodeError) as error:
        print(f"明日方舟同步失败：{error}", file=sys.stderr)
        raise SystemExit(1)
