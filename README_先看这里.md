# 明日方舟 → live2d-game-artifact-gallery 本地接入包

这是针对 GitHub 仓库 `h520yt/live2d-game-artifact-gallery` 的**增量补丁**，不新建第二套展示柜，不包含版权素材，也不提交到 GitHub。

## Windows PowerShell 一次性接入

1. 将本压缩包**全部文件直接解压到原展示柜仓库根目录**，应看到 `apply_arknights.py` 与 `games/arknights/`。
2. 在 VS Code 终端进入原仓库，按顺序执行：

```powershell
python apply_arknights.py
python games/arknights/scripts/sync.py index
python games/arknights/scripts/sync.py static --only 凯尔希 --limit 5
python games/arknights/scripts/sync.py dynamic --only 凯尔希 --limit 5
python scripts/gallery.py serve --port 8000
```

3. 在浏览器中打开：<http://127.0.0.1:8000/gallery/>。选择“明日方舟”；也可直达 <http://127.0.0.1:8000/games/arknights/viewer/>。

其他玩法、安装选项和技术边界：`games/arknights/README.md`。

## 说明

- 安装器仅给 `gallery/plugins.json` 追加 `arknights` 注册项，必要时给统一目录 `gallery/app.js` 增加经过白名单限制的缩略图展示；原文件会备份为 `gallery/app.js.arknights.bak`。
- 不会修改、删除或覆盖其他游戏的本地素材；不会执行任何 Git commit、push、PR 操作。
- 运行 `index` 只更新元数据与角色/时装条目，原画和模型由 `static`、`dynamic` 命令按需下载。
- 在当前执行环境中完成了 Python 单测、JS 语法与安装器幂等性验证；**未在你的 Windows 电脑上做 WebGL 动态画面验收**，运行时可能还需要进一步排查兼容性。
