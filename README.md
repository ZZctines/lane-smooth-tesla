# SR显示增强 for Tesla INFOZ (2026.26.200.11)

Tesla（INFOZ 2026.26.200.11）的 SR（自动驾驶可视化 BEV）显示补丁：修改
`libApVizGodot.so.1.0.0` 与 `ap_visualization.zip`，统一增强 SR 显示——灰底、
车道线、双黄线、附加显示、摄像头视野、卡车缩放、地图补线等。
替换早期的“车道合并版”（`f557ffa7…` / `ddd2aff1…`）。

车道平滑（灰底稳定 + 标线平滑淡入淡出）只是本次增强中的一项修复。

## 效果展示

多车道 SR（灰底稳定、双黄线单笔黄、卡车真实尺寸、200m 衰减、视野拉远）：

![SR 多车道灰底](docs/sr-01-lanes.png)

普通车道线（灰底 + 平滑淡入淡出、蓝白车道线）：

![SR 普通车道线](docs/sr-02-ego-lanes.png)

## 增强项目一览

### 1. 车道平滑（本次新增，替换旧 #27）

| 项目 | 实现效果 |
|---|---|
| 灰底稳定 | 不再用等点数 / 5cm 配对：按纵向共同区间对两条 Hermite 样条分段，重算局部切向；左右点列不同步、弯道、单边缺失时灰底不闪、不断裂；无重叠不外推 |
| 标线平滑淡入淡出 | 相邻车道线强度加入独立时间渐变：出现 0.240s / 退出 0.180s；强度 = 0.60 + 0.40 × t²(3−2t)（t 为原厂左右插值）；几何还在时 t 回 0 不会单独让侧线消失 |
| 灰底权重 | 本车道基础灰底 0.34；侧车道 0.20 × 本侧权重；线色 A 进入最后四分之一时灰底向零收拢 |
| 换道保留 | 换道保留原 350ms 身份混合 |
| 仅普通车道生效 | 仅普通 Type 4 车道和原厂平移补线；彩虹 / 雪地不强加灰底 |

### 2. SR 显示增强（继承自旧合并版；每项对应一个功能增强）

| # | 位置（FILE 偏移） | 功能增强 | 实现效果 |
|---|---|---|---|
| 20 | `1439984` | BEV / 城市 / LaneGraph 可视化 | showBev 恒 1.0f，原版按场景标志会回 0 |
| 22 | `1353217, 1353220` | 普通车道线绘制 | 强制进入普通车道主循环 C1，不再走本车道专用循环 |
| 23 | `1670048` | 停止线显示 | 停止线判定恒走白纹理分支 |
| 24 | `1473216` | 车道强度保持 | laneHealth 的 B 取 0，避免 showBev=1 把车道强度目标压成 0 |
| 25 | `1582881, 2049900, 2049950, 1968243, 2246032, 2245214` | 四项附加显示 | B1 减速带 / B2-B3 Sparse Ego Road 线 / B4 视野外车辆提示 / B5-B6 其他车辆灯效 |
| 26 | `577496(1.75→2.05), 577600(1.25→1.35), 577384(1.50→1.70)` | SR 摄像头视野拉远 | 三个默认缩放常量改写（方案 C）；1.25→1.35 影响 sdf_warn_dist，1.50→1.70 影响多项乘数 |
| 28 | `1928631` | USS 距离显示 | 显示许可 Y1 跳过 Vision 清零，保留原有判断 |
| 32 | `2251260` | 卡车 / 挂车真实尺寸缩放 | 去掉“必须 R 挡或城市模式”限制，任何挡位按感知尺寸自适应 |
| 33 | `1478682, 1478749` | 地图补线 + 200m 衰减 | 放开左右地图补线门控（200m 衰减本体在 shader） |
| hook `gold` | `0x1896F0` | 双黄线单笔黄色 | 双黄线只染一笔黄 #E5A900 |
| hook `side`/`ego` | `0x14B8DF`, `0x14C29A`, `0x14C0D4` | 车道侧线 / 本车道提交 | 左侧 / 右侧提交、本车道首次提交；新版改走 `lane_smooth.c` 代码页 |

### 3. 路口鸟瞰视角（`junction_camera.py`）

| 条件 / 位置 | 功能增强 | 实现效果 |
|---|---|---|
| `0x141b10` 判定代码块 | 路口鸟瞰自动切视角 | 左右车道数之和 `mapLanesTotalUnfiltered()` ≥ 2，且停止线距离 `stopLineDistance()` 在 0~25m → 自动切到 SR 鸟瞰视角（camera pose `0x13`） |
| `0x142992` / `0x14193b` | 回退与计时器绕过 | 不满足时回原判定路径（`active` 清零，原 Type 23 不会误选 pose 19）；绕过 pose 0x13 的 3s 视角间锁定，保留同 pose 抑制与正常混合 |

### 4. 资源包（`ap_visualization.zip`）

| 文件 | 改动 |
|---|---|
| `shaders/spline_segment.shader` | 灰底顶点横向偏移（`u_dashed < -6.0` 分支）；200m 动态衰减；灰底用 `color.g` 作为 ALBEDO；归一化 alpha 羽化；**Type 4 横线修正**：虚线相位改用沿切线投影 `dot(p.xy,t)`，端点 ±0.35m 交叠（透射率合成），斜向段底色单独收淡 —— 90° 横线时标线不再消失 |
| `skins/m3_day_colors.tres` / `m3_night_colors.tres` / `m3_daydark_colors.tres` | 日夜车道线配色（`lane_line_disengaged` / `lane_line_unavailable` 两色白/灰） |

保留：原双黄线单笔、200m 上限、三套皮肤日夜配色。

### 新版库包含的全部改动（合并说明）

新库以原版 `libApVizGodot.so.1.0.0` 为基线，叠加：
1. 旧合并库的 4 个 hook（`gold` `0x1896F0`、`side` `0x14B8DF` / `0x14C29A`、
   `ego` `0x14C0D4`）+ 新代码页；
2. 旧 dd 补丁 #20、#22、#23、#24、#25、#26、#28、#32、#33（逐项功能见上表）；
3. #27 由 `lane_smooth.c` 取代（即“车道平滑”：灰底稳定 + 时间渐变）。

说明：
- 旧 #31（双黄线只染一笔黄，hook `0x1896F0` → cave `0xFC904`）不再单独叠，已由
  新版 `gold` hook 接管（效果相同）。
- #21（updateDasDevMode）按确认不做；合并库保持原字节 0。

## 目录

- `README-SR显示增强.md` — 实车执行逐行操作（前置条件、多层清理、上传、绑定、校验、回退）
- `source/` — 构建与测试脚本（不随仓库分发编译产物）
  - `_build_ca.py` — 生成新库（dd 补丁 + lane_smooth 注入）
  - `_build_cz.py` — 生成新资源包（shader + tres）
  - `junction_camera.py` — 路口鸟瞰视角（在 smooth 库上打 3 处补丁）
  - `lane_smooth.c` — 车道平滑渲染逻辑与渲染 hook（绘制帧、权重、侧线、ego、金线）
  - `native.py` / `smooth.py` — ELF 注入与代码编译
  - `test_smooth.c` / `tests/` — 离线函数测试与 QEMU 测试
- `SHA256SUMS.txt` — 产物校验

## 关键校验值

| 文件 | SHA-256 |
|---|---|
| `libApVizGodot.so.1.0.0`（SR 增强基线） | `cd80f22434d5922971b8c1aad18a90baf776e4a26618845fba998fe38c0a624b` |
| `libApVizGodot.so.1.0.0`（+ 路口鸟瞰视角） | `abfd2767deb40648d5a44ca13d1edcb7cdd85c99d646232eb8528c27f71dba72` |
| `ap_visualization.zip`（SR 增强基线） | `eb252881917f98b43376123420ab15eb744a8fae80c7d5ee55e8c89fa44fb1d6` |
| `ap_visualization.zip`（+ Type 4 横线修正） | `c03c44875e2a05d2a00d4e99fad0d77129499fb23cba277245d37e66726dacd9` |

原版基线（清完旧层后必须一致）：

```text
ORIG_LIB=2b302656634bd2acfbfc0e7c4e16c07c253bddf3503e00a7b60e6acda98faa6d
ORIG_ZIP=c87b77f94d0cb5871e52e81ac01ff29b68f5fd1f41a77a7e33fe004ced9eabf0
```

旧合并版（将被本版替换）：`f557ffa7…` / `ddd2aff1…`

## 构建（脚本复现）

```bash
# 设置源根目录（默认当前目录），结构见下方说明
export CARRAW_ROOT=/path/to/rawbin
python source/_build_ca.py      # 生成 libApVizGodot.so.1.0.0（SR 增强基线 cd80f224…）
python source/_build_cz.py      # 生成 ap_visualization.zip（Type4 横线 c03c4487…）
python source/junction_camera.py --side-min 2
                                # 在 smooth 库上打路口鸟瞰补丁 → abfd2767…
```

需要 Python3 + pyelftools + keystone-engine（`junction_camera.py`）+ 原版输入文件。
`CARRAW_ROOT` 下需有 `run/2026.26.200.11/driving-visualization/...`（原版库/zip）与
`run/2026.26.200.11/car-menu-smooth/`（输出目录）。

## 安装摘要

完整步骤见 `README-SR显示增强.md`。简要：

1. PC 上传 `libApVizGodot.so.1.0.0`、`ap_visualization.zip` 到
   `/var/car-menu/libApVizGodot.new`、`/var/car-menu/ap_visualization.new`。
2. 车机先 `sv stop apviz`，逐层**普通** `umount` 清掉旧的同名挂载（不要 `umount -l`，
   不要先 `mv` 覆盖正在被引用的 `.patch`），确认 `$A/$Z` 是原版哈希。
3. `mv` 新文件到 `/var/car-menu/libApVizGodot.patch`、`ap_visualization.patch`，
   `chmod 644`，`sha256sum -c` 校验。
4. `mount --bind` 两个文件；`libApVizGodot` 需要 `remount,bind,exec,nosuid,nodev`。
5. `sv restart apviz`，`sha256sum $A $Z` 与关键字节核对。

## 回退 / 清理

```bash
# 回到原版：停 apviz → 逐层 umount → 校验原版哈希 → sv start apviz
```

（完整命令与 `apv_*` 清理函数见 `README-SR显示增强.md` 的「回退」一节）

## 说明

- 仅适用于 2026.26.200.11 INFOZ x86_64 的 `/usr/tesla/UI/lib/libApVizGodot.so.1.0.0`
  与 `/usr/tesla/UI/assets/ap_visualization.zip`。
- 不写 `/usr` 原件，只操作 `/var/car-menu` 副本 + bind；重启后挂载消失。
- 离线 QEMU/函数测试通过；未运行完整 Godot GUI、未实车验证。
- 已知限制：超过 64 点/64 段底色的数据仍可绘制但缺失时可能直接消失；不做跨形状轨迹预测。