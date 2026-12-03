# 明日方舟 · 展示柜接入

本插件沿用主仓库的 `generic-assets-v1` / `SkinGallery` / `GalleryViewerBridge`；保留其他游戏现有的运行时、manifest 与下载逻辑，不新增批次页面。单款皮肤在目录里只出现一张卡片，可以在大舞台切换 **原画 / Spine 动态**（确有对应资源时）。

## 在原项目根目录执行

解压接入包到原展示柜仓库根目录，确保有 `games/arknights/` 以及 `apply_arknights.py`。

```powershell
# 注册本地游戏插件，不执行 Git 操作
python apply_arknights.py

# 首次同步索引：只读取远端元数据，建立角色和皮肤清单；不下载原画与模型
python games/arknights/scripts/sync.py index

# 根据中文名精确匹配安装原画、精二图与时装原画；默认最多 5 套
python games/arknights/scripts/sync.py static --only 凯尔希 --limit 10

# 安装动态立绘及 Spine 3.8 WebGL 运行时；默认最多 5 套
python games/arknights/scripts/sync.py dynamic --only 凯尔希 --limit 5

# 更新全部原画资源目录（不是全量素材下载）
python games/arknights/scripts/sync.py index --refresh

# 刷新跨游戏索引并启动展示柜
python scripts/gallery.py serve --port 8000
```

访问 `http://127.0.0.1:8000/gallery/`，选择“明日方舟”，或者直接访问 `http://127.0.0.1:8000/games/arknights/viewer/`。数据更新后重启服务以重建总索引。

支持 `--only 角色中文名 / 皮肤名 / skinId`，支持 `--limit 10` 限量安装。**只有明确传入 `--all` 才对所有匹配项进行批量下载**。切勿在没有足够空间时直接使用 `--all`，因为原画/骨骼动画素材可达数 GB。重复下载会跳过通过校验的缓存；索引更新不删除已安装文件。

## 资源来源

- `yuanyan3060/ArknightsGameResource`：`gamedata/excel/skin_table.json`、`character_table.json`、`skin` 大幅立绘和 `portrait` 缩略图；使用 `portraitId` 严格匹配文件名，不使用猜测的地址当作已安装资源。
- `arkpedia/arkpedia-l2d-assets`：`manifest.json` 与各个真实 Spine 3.8 动态角色 `model.json`，只获取骨骼数据、atlas 与分页贴图；可用动作按模型实际 `animations` 读取。
- `SHUAXINDIARY/ArknightsLive2d-Web`：复用其 Spine 3.8 WebGL runtime，第一次安装动态模型时单独下载到本地 `games/arknights/vendor/`，不随本代码分发。

## 能力和边界

- 已实现：按中文角色名/皮肤名搜索；初始、精二、时装目录；六星等稀有度标签；PNG 原画显示与保存；Spine 骨骼动态播放/动作切换；拖动与缩放；统一目录和收藏/深链；文件存在性及 SHA256（Spine）校验；缓存文件原子替换。
- Spine 主体动画 **不等于** 明日方舟游戏内完整动态场景复现。背景 prefab、Unity shader 和粒子特效并非均由基础 Spine runtime 绘制，初版不声称效果已经 100% 还原。
- 当前不处理 `^sp_dyn` 备用视觉形态，不下载游戏客户端，不绕过鉴权；只连接公开资源。
- 素材、源数据缓存与 Spine 运行时均保存在本地 `games/arknights/data/` / `vendor/` 下，不提交版权素材到 Git。
- 是否实际能加载所选动态图仍要在你的 Windows 本地运行后，用浏览器完成 WebGL 实图验收。未安装素材不显示为已验收。

## 常见故障

| 现象 | 处理 |
| --- | --- |
| 缺少访问 `api.github.com` 的权限、403 | 检查网络/代理、GitHub 访问限制，稍后 `index --refresh` |
| 原画有卡片但无法打开 | 执行 `static --only 角色名`；只有源站有实际 PNG 的条目才在目录出现 |
| 动态模型缺运行时 | `python games/arknights/scripts/sync.py runtime-only` |
| 已下载却显示缺失 | 重启 `python scripts/gallery.py serve`，重新打开页面（禁用旧 manifest 缓存） |
| 动画缺少原版粒子/背景 | Spine 运行时只画骨骼和 atlas；这是尚未实现的场景层扩展，不是下载损坏 |

> 原始美术作品版权归其权利人所有。第三方素材仓库的使用与许可证请以各仓库的原始声明为准。本模块定位为个人本地资源整理及预览。
