"use strict";
/* 明日方舟专属查看器：复用统一卡片/舞台/Bridge，动态使用 Spine 3.8 WebGL。 */
(async () => {
  const $ = id => document.getElementById(id);
  const GAME = "arknights";
  let gallery = null;
  let rows = [];
  let selected = null;
  let displayMode = "art";
  let loadToken = 0;
  let raf = 0;
  let currentSpine = null;
  let artCamera = { x: 0, y: 0, scale: 1 };
  let modelCamera = { x: 0, y: 0, scale: 1 };
  let activePointer = null;
  const canvas = $("ark-canvas");
  const art = $("ark-art");
  const hint = $("ark-hint");
  const animationSelect = $("ark-animations");

  // 本地路径不接收外链或目录穿越。元数据中远程 thumbnail_url 仅用作卡片封面。
  function imagePath(asset, group) {
    if (!asset || !/^ak_[a-f0-9]{20}$/.test(asset.id)) return null;
    const path = `../data/${group}/${asset.id}.png`;
    return Array.isArray(asset.roles?.artwork) && group === "artworks"
      ? asset.roles.artwork.includes(path) ? path : null
      : path;
  }

  function message(value) {
    hint.textContent = value;
    hint.hidden = false;
  }

  function clearStage() {
    loadToken += 1;
    if (raf) cancelAnimationFrame(raf);
    raf = 0;
    currentSpine = null;
    art.hidden = true;
    art.removeAttribute("src");
    canvas.hidden = true;
    animationSelect.hidden = true;
    $("reset-camera").hidden = true;
    $("save-art").hidden = true;
    hint.hidden = true;
  }

  function setButtons() {
    $("mode-art").classList.toggle("active", displayMode === "art");
    $("mode-spine").classList.toggle("active", displayMode === "spine");
    $("mode-spine").hidden = !selected?.metadata?.model_source;
  }

  function setArtTransform() {
    art.style.transform = `translate(${artCamera.x}px,${artCamera.y}px) scale(${artCamera.scale})`;
  }

  function showArt() {
    clearStage();
    displayMode = "art";
    setButtons();
    artCamera = { x: 0, y: 0, scale: 1 };
    setArtTransform();
    if (!selected?.metadata?.art_installed) {
      message("该皮肤的完整原画尚未安装。\n运行 python games/arknights/scripts/sync.py static --only " +
        (selected?.metadata?.skin_id || "<skin_id>") + " --limit 1");
      return;
    }
    const path = imagePath(selected, "artworks");
    if (!path) {
      message("资源路径异常，无法加载原画。");
      return;
    }
    art.onerror = () => {
      art.hidden = true;
      $("save-art").hidden = true;
      message("本地立绘文件无法读取，请重新运行静态资源同步。 ");
    };
    art.onload = () => {
      if (!selected || art.getAttribute("src") !== path) return;
      hint.hidden = true;
      $("save-art").hidden = false;
      $("reset-camera").hidden = false;
    };
    art.hidden = false;
    art.src = path;
    $("ark-tip").textContent = "拖动平移 · 滚轮缩放 · 可导出原画 PNG";
  }

  function chooseAnimation(name) {
    if (!currentSpine || !currentSpine.animations.includes(name)) return false;
    const state = currentSpine.state;
    const idle = currentSpine.animations.includes("Idle") ? "Idle"
      : currentSpine.animations.find(n => /^idle$/i.test(n));
    const repeat = /^idle$|^loop$/i.test(name);
    state.setAnimation(0, name, repeat);
    if (!repeat && idle && idle !== name) state.addAnimation(0, idle, true, 0);
    animationSelect.value = name;
    return true;
  }

  function renderFrame() {
    const state = currentSpine;
    if (!state || canvas.hidden || displayMode !== "spine") return;
    const { gl, player, batcher, shader, renderer, mvp } = state;
    const cw = Math.max(1, canvas.clientWidth);
    const ch = Math.max(1, canvas.clientHeight);
    const ratio = Math.min(2, window.devicePixelRatio || 1);
    const w = Math.floor(cw * ratio);
    const h = Math.floor(ch * ratio);
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
      gl.viewport(0, 0, w, h);
    }
    const now = performance.now() / 1000;
    const delta = Math.min(0.1, Math.max(0, now - state.lastTime));
    state.lastTime = now;
    player.state.update(delta);
    player.state.apply(player.skeleton);
    player.skeleton.updateWorldTransform();

    // 每帧拟合包围盒，避免人物被裁切；缩放和平移只修改 WebGL 视野。
    const offset = new spine.Vector2();
    const size = new spine.Vector2();
    player.skeleton.getBounds(offset, size, []);
    const baseW = Math.max(1, size.x);
    const baseH = Math.max(1, size.y);
    const fit = Math.max(0.0001, Math.min(cw / baseW, ch / baseH) * 0.89);
    const worldW = cw / fit / modelCamera.scale;
    const worldH = ch / fit / modelCamera.scale;
    const centerX = offset.x + size.x / 2 - modelCamera.x;
    const centerY = offset.y + size.y / 2 + modelCamera.y;
    mvp.ortho2d(centerX - worldW / 2, centerY - worldH / 2, worldW, worldH);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    shader.bind();
    shader.setUniformi(spine.webgl.Shader.SAMPLER, 0);
    shader.setUniform4x4f(spine.webgl.Shader.MVP_MATRIX, mvp.values);
    batcher.begin(shader);
    renderer.premultipliedAlpha = player.premultipliedAlpha;
    renderer.draw(batcher, player.skeleton);
    batcher.end();
    shader.unbind();
    raf = requestAnimationFrame(renderFrame);
  }

  async function showSpine() {
    clearStage();
    displayMode = "spine";
    setButtons();
    if (!selected?.metadata?.model_source) {
      message("该皮肤没有可用的动态立绘记录。请切换静态原画。");
      return;
    }
    if (!selected.metadata.model_installed) {
      message("该 Spine 模型尚未在本机完整安装。\n运行 python games/arknights/scripts/sync.py dynamic --only " +
        selected.metadata.skin_id + " --limit 1");
      return;
    }
    if (typeof spine === "undefined" || !spine.webgl) {
      message("缺少 Spine 3.8 网页运行时。\n运行 python games/arknights/scripts/sync.py runtime-only，然后刷新页面。");
      return;
    }
    const id = selected.id;
    if (!/^ak_[a-f0-9]{20}$/.test(id)) {
      message("非法模型 ID");
      return;
    }
    const token = loadToken;
    message("正在载入 Spine 动态模型…");
    const root = `../data/models/${id}/`;
    try {
      const response = await fetch(root + "model.json", { cache: "no-store" });
      if (!response.ok) throw new Error("模型元数据缺失：HTTP " + response.status);
      const meta = await response.json();
      if (!String(meta.spineVersion || "").startsWith("3.8.")) {
        throw new Error("目前仅支持 Spine 3.8，检测到 " + meta.spineVersion);
      }
      const skeletonFile = meta.skeleton?.file;
      const atlasFile = meta.atlas?.file;
      if (![skeletonFile, atlasFile].every(s => typeof s === "string" && /^[\w.-]+$/.test(s))) {
        throw new Error("模型清单包含非法文件名");
      }
      if (token !== loadToken) return;
      canvas.hidden = false;
      const gl = canvas.getContext("webgl", { alpha: true }) || canvas.getContext("experimental-webgl", { alpha: true });
      if (!gl) throw new Error("浏览器无法启动 WebGL，请检查显卡硬件加速");
      const manager = new spine.webgl.AssetManager(gl);
      const skeletonUrl = root + skeletonFile;
      const atlasUrl = root + atlasFile;
      if (skeletonFile.endsWith(".skel")) manager.loadBinary(skeletonUrl);
      else manager.loadText(skeletonUrl);
      manager.loadTextureAtlas(atlasUrl);
      const started = performance.now();
      while (!manager.isLoadingComplete()) {
        if (token !== loadToken) return;
        if (performance.now() - started > 30000) throw new Error("模型加载超时，请检查文件完整性");
        await new Promise(resolve => setTimeout(resolve, 70));
      }
      if (token !== loadToken) return;
      const atlas = manager.get(atlasUrl);
      const skeletonRaw = manager.get(skeletonUrl);
      if (!atlas || !skeletonRaw) throw new Error("骨骼或 Atlas 加载失败，可能缺少贴图文件");
      const loader = new spine.AtlasAttachmentLoader(atlas);
      const parser = skeletonFile.endsWith(".skel") ? new spine.SkeletonBinary(loader) : new spine.SkeletonJson(loader);
      const skeletonData = parser.readSkeletonData(skeletonRaw);
      const skeleton = new spine.Skeleton(skeletonData);
      const stateData = new spine.AnimationStateData(skeletonData);
      const playback = new spine.AnimationState(stateData);
      const animations = skeletonData.animations.map(a => a.name);
      if (!animations.length) throw new Error("模型不包含可播放动作");
      const shader = spine.webgl.Shader.newTwoColoredTextured(gl);
      const batcher = new spine.webgl.PolygonBatcher(gl);
      const renderer = new spine.webgl.SkeletonRenderer(gl);
      const mvp = new spine.webgl.Matrix4();
      const idle = animations.find(a => /^idle$/i.test(a)) || animations[0];
      playback.setAnimation(0, idle, true);
      currentSpine = {
        gl, manager, shader, batcher, renderer, mvp, animations, state: playback,
        lastTime: performance.now() / 1000,
        player: { skeleton, state: playback, premultipliedAlpha: meta.premultipliedAlpha !== false },
      };
      modelCamera = { x: 0, y: 0, scale: 1 };
      animationSelect.replaceChildren();
      animations.forEach(name => {
        const option = document.createElement("option");
        option.value = name;
        option.textContent = name;
        animationSelect.appendChild(option);
      });
      animationSelect.value = idle;
      animationSelect.hidden = false;
      $("reset-camera").hidden = false;
      $("ark-tip").textContent = "Spine 3.8 · 拖动平移 · 滚轮缩放 · 上方切换动作";
      hint.hidden = true;
      raf = requestAnimationFrame(renderFrame);
    } catch (error) {
      if (token !== loadToken) return;
      canvas.hidden = true;
      message("动态立绘加载失败：" + error.message + "\n请检查资源校验与浏览器控制台。");
    }
  }

  function openAsset(row) {
    selected = row.asset;
    $("selected").textContent = selected.title || selected.id;
    $("detail").textContent = (selected.metadata?.type || "角色") + " · " +
      (selected.metadata?.model_source ? "静态 / 动态" : "静态原画") +
      " · " + (selected.metadata?.skin_id || selected.id);
    if (selected.metadata?.art_installed) showArt();
    else if (selected.metadata?.model_installed) showSpine();
    else showArt();
    return true;
  }

  function resetCamera() {
    if (displayMode === "spine") modelCamera = { x: 0, y: 0, scale: 1 };
    else {
      artCamera = { x: 0, y: 0, scale: 1 };
      setArtTransform();
    }
  }

  $("mode-art").onclick = showArt;
  $("mode-spine").onclick = showSpine;
  $("reset-camera").onclick = resetCamera;
  animationSelect.onchange = () => chooseAnimation(animationSelect.value);
  $("save-art").onclick = () => {
    if (!selected?.metadata?.art_installed || art.hidden) return;
    const href = imagePath(selected, "artworks");
    if (!href) return;
    const link = document.createElement("a");
    link.href = href;
    link.download = selected.id + ".png";
    document.body.appendChild(link);
    link.click();
    link.remove();
  };
  $("ark-stage").addEventListener("wheel", event => {
    if (hint.hidden === false) return;
    event.preventDefault();
    const factor = event.deltaY < 0 ? 1.1 : 1 / 1.1;
    if (displayMode === "spine") modelCamera.scale = Math.max(.25, Math.min(6, modelCamera.scale * factor));
    else {
      artCamera.scale = Math.max(.3, Math.min(8, artCamera.scale * factor));
      setArtTransform();
    }
  }, { passive: false });
  $("ark-stage").addEventListener("pointerdown", event => {
    if (event.target !== art && event.target !== canvas) return;
    activePointer = { id: event.pointerId, x: event.clientX, y: event.clientY };
    event.target.setPointerCapture?.(event.pointerId);
  });
  $("ark-stage").addEventListener("pointermove", event => {
    if (!activePointer || event.pointerId !== activePointer.id) return;
    const dx = event.clientX - activePointer.x;
    const dy = event.clientY - activePointer.y;
    activePointer.x = event.clientX;
    activePointer.y = event.clientY;
    if (displayMode === "spine") {
      const b = currentSpine?.player?.skeleton;
      if (!b) return;
      modelCamera.x += dx / modelCamera.scale;
      modelCamera.y += dy / modelCamera.scale;
    } else {
      artCamera.x += dx;
      artCamera.y += dy;
      setArtTransform();
    }
  });
  for (const eventName of ["pointerup", "pointercancel", "lostpointercapture"]) {
    $("ark-stage").addEventListener(eventName, () => { activePointer = null; });
  }

  try {
    const response = await fetch("manifest.json", { cache: "no-store" });
    if (!response.ok) throw new Error("HTTP " + response.status);
    const manifest = await response.json();
    if (manifest.schema_version !== 1 || !Array.isArray(manifest.assets)) throw new Error("清单版本无效");
    rows = manifest.assets.map(asset => {
      const ready = !!(asset.metadata?.art_installed || asset.metadata?.model_installed);
      // 浏览器卡片可以读取公开来源的远程缩略图，但它不算「本地已安装」。
      const fallback = typeof asset.metadata?.thumbnail_url === "string" &&
        asset.metadata.thumbnail_url.startsWith("https://raw.githubusercontent.com/yuanyan3060/ArknightsGameResource/")
        ? asset.metadata.thumbnail_url : null;
      return { key: asset.id, title: asset.title || asset.id,
        subtitle: (asset.metadata?.type || "皮肤") + (asset.metadata?.model_source ? " · Spine" : ""),
        status: ready ? "本地已安装" : "待安装", ready,
        preview: asset.preview || fallback, asset };
    });
    gallery = SkinGallery.create({
      grid: $("items"), search: $("search"), sort: $("sort"),
      count: $("count"), detail: $("detail-view"), onOpen: openAsset,
      onClose: () => { selected = null; clearStage(); },
    });
    gallery.setItems(rows);
    $("back-to-catalog").onclick = () => gallery.close();
    $("prev").onclick = () => gallery.navigate(-1);
    $("next").onclick = () => gallery.navigate(1);
    $("catalog-status").textContent = `已索引 ${rows.length} 套素材候选；本页只显示已安装的本地封面，完整原画和动态模型需在本地安装。`;
    window.GalleryViewerBridge?.register({
      game: GAME,
      open: id => gallery.open(id),
      listRoles: () => selected ? ["artwork", ...(selected.metadata?.model_source ? ["model"] : [])] : [],
      selectRole: role => {
        if (role === "artwork") { showArt(); return true; }
        if (role === "model" && selected?.metadata?.model_source) { showSpine(); return true; }
        return false;
      },
      listActions: () => currentSpine?.animations || [],
      playAction: name => chooseAnimation(name),
    });
  } catch (error) {
    $("catalog-status").textContent = "明日方舟清单读取失败：" + error.message;
  }
})();
