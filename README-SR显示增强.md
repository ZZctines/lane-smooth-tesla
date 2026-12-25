=====================================================================
 SR显示增强 · 实车执行（替换合并版）
 固件 2026.26.200.11 · 2026-12-23
 产物: libApVizGodot.so.1.0.0
       ap_visualization.zip
=====================================================================

 本版解决什么
 ------------
  · 灰底不稳定：旧合并库用等点数/5cm 配对，左右线点列不同步时灰底线会闪、
    跳变、断裂。本版按纵向共同区间对两条 Hermite 样条分段，重算局部切向，
    不再要求等点数，不满足 5cm 也不再丢段；无重叠不外推。
  · 标线过渡不自然：旧 #27 只给相邻车道线一个固定下限 0.60。本版加入
    独立时间渐变（出现 0.240s / 退出 0.180s）：
    强度 = 0.60 + 0.40 * t²(3-2t)，t 为原厂左右插值；
    几何还在时 t 回 0 不会单独让侧线消失。
  · 灰底侧车道权重、本车道基础灰底 0.34、侧车道 0.20、线色 A 进入最后
    四分之一时灰底向零收拢，换道保留 350ms 身份混合。
  · 仅作用于普通 Type 4 车道和原厂平移补线；彩虹/雪地不强加灰底。
  · 路口鸟瞰视角（junction_camera.py）：左右车道数之和 >= 2 且停止线距离
    0~25m 时自动切 SR 鸟瞰视角（camera pose 0x13）；绕过 3s 视角锁定。
  · Type 4 横线标线修正（_build_cz.py）：道路横线（90°）时虚线/双线不再
    消失；端点 ±0.35m 交叠透射率合成，斜向段底色单独收淡。

 成品与校验（车上核对）
 ----------------------
  新库 libApVizGodot.so.1.0.0    2,627,856 B
       SHA cd80f22434d5922971b8c1aad18a90baf776e4a26618845fba998fe38c0a624b
  +路口鸟瞰 libApVizGodot.so.1.0.0（junction_camera.py）
       SHA abfd2767deb40648d5a44ca13d1edcb7cdd85c99d646232eb8528c27f71dba72
  新包 ap_visualization.zip     162,966,704 B
       SHA eb252881917f98b43376123420ab15eb744a8fae80c7d5ee55e8c89fa44fb1d6
  +横线修正 ap_visualization.zip（_build_cz.py）
       SHA c03c44875e2a05d2a00d4e99fad0d77129499fb23cba277245d37e66726dacd9

  原版基线（清完旧层后必须一致）:
    ORIG_LIB=2b302656634bd2acfbfc0e7c4e16c07c253bddf3503e00a7b60e6acda98faa6d
    ORIG_ZIP=c87b77f94d0cb5871e52e81ac01ff29b68f5fd1f41a77a7e33fe004ced9eabf0
  旧合并版（将被本版替换）:
    f557ffa7… / ddd2aff1…

 新库包含
 --------
  官方合并库的 4 个 hook（0x1896F0 gold / 0x14B8DF side / 0x14C29A side /
  0x14C0D4 ego + 新代码页） + 旧 dd 补丁 #20,22,23,24,25,26,28,32,33。
  #21 updateDasDevMode 不做；旧 #31 不再叠；#27 由 lane_smooth.c 的显示强度
  与时间处理替代。
  新包 = 原版 ap_visualization.zip + 合并 shader（只改灰底顶点横向偏移）+
  三套皮肤日夜配色；原双黄线单笔、200m 上限保留。

 现场禁止顺序
 ------------
  不要先 mv 覆盖正在被旧挂载引用的 .patch 文件，也不要用 umount -l 强卸
  多层。正确顺序：先逐层卸净旧挂载 → 确认 $A/$Z 是原版哈希 → 再 mv 新文件
  → 再 bind。否则旧挂载 root 会变成 ...//deleted，mount --bind 可能报
  No such file or directory。

 车上执行（root Bash，先 P 档/驻车，逐行）
 =====================================================================

 0  变量 + 多层清理函数
 ----------------------
export PATH=/bin:/usr/bin:/sbin:/usr/sbin:/usr/local/bin
A=/usr/tesla/UI/lib/libApVizGodot.so.1.0.0
Z=/usr/tesla/UI/assets/ap_visualization.zip
CA=/var/car-menu/libApVizGodot.patch
CZ=/var/car-menu/ap_visualization.patch
NA=/var/car-menu/libApVizGodot.new
NZ=/var/car-menu/ap_visualization.new
ORIG_LIB=2b302656634bd2acfbfc0e7c4e16c07c253bddf3503e00a7b60e6acda98faa6d
ORIG_ZIP=c87b77f94d0cb5871e52e81ac01ff29b68f5fd1f41a77a7e33fe004ced9eabf0
NEW_LIB=cd80f22434d5922971b8c1aad18a90baf776e4a26618845fba998fe38c0a624b
NEW_ZIP=eb252881917f98b43376123420ab15eb744a8fae80c7d5ee55e8c89fa44fb1d6

apv_layers() { awk -v t="$1" -v p="/car-menu/$2" '$5=="/var"{k++;v=$3} $5==t{n++;d[$3]=1;if($4!=p && $4!=p"//deleted")bad=1} END{if(k!=1 || bad)exit 1;for(x in d)if(x!=v)exit 1;print n+0}' /proc/self/mountinfo; }
apv_pop() { local n left; left=$3; while :; do n=$(apv_layers "$1" "$2") || return 1; test "$n" = "$left" || return 1; test "$left" != 0 || return 0; /bin/umount "$1" || return 1; left=$((left-1)); done; }
apv_empty() { test "$(apv_layers "$A" libApVizGodot.patch)" = 0 && test "$(apv_layers "$Z" ap_visualization.patch)" = 0; }
apv_clear_both() { local na nz; na=$(apv_layers "$A" libApVizGodot.patch) || return 1; nz=$(apv_layers "$Z" ap_visualization.patch) || return 1; echo "layers lib=$na zip=$nz"; apv_pop "$A" libApVizGodot.patch "$na" && apv_pop "$Z" ap_visualization.patch "$nz" && apv_empty; }
apv_gate() { local ns; ns=$(readlink /proc/self/ns/mnt) && test -n "$ns" && test "$ns" = "$(readlink /proc/1/ns/mnt)" && test "$(cat /etc/customer-version)" = 2026.26.200.11 && test "$(cat /etc/product-platform)" = infoz && test -f "$A" && test -f "$Z" && /sbin/sv status apviz | grep -q '^run: apviz:'; }
apv_stock() { printf '%s  %s\n' "$ORIG_LIB" "$A" | sha256sum -c - && printf '%s  %s\n' "$ORIG_ZIP" "$Z" | sha256sum -c - && apv_empty; }
apv_restore_stock() { apv_gate && /sbin/sv stop apviz && sleep 2 && apv_clear_both && apv_stock && /sbin/sv -w 15 start apviz && sleep 5 && /sbin/sv status apviz && pidof godot; }

 1  只读现状
 ----------------------
na=$(apv_layers "$A" libApVizGodot.patch 2>/dev/null || echo BAD)
nz=$(apv_layers "$Z" ap_visualization.patch 2>/dev/null || echo BAD)
echo "layers: lib=$na zip=$nz"
awk -v a="$A" -v z="$Z" '$5==a || $5==z {print "id="$1, "parent="$2, "dev="$3, "root="$4, "target="$5}' /proc/self/mountinfo
stat -c '%d:%i links=%h size=%s %n' "$A" "$Z" "$CA" "$CZ"
/sbin/sv status apviz
# root 含 //deleted 表示旧挂载引用被 mv 替换的旧 inode；layers 非 0 表示有旧层。

 2  停 apviz 并逐层卸净旧挂载（必须看到两个 OK 才继续）
 ----------------------
# 普通 umount 遇到运行中的 apviz 映射库会返回 target is busy。
# 先停 apviz 释放 $A/$Z 引用，再清层；清完原版校验通过后才 mv/bind 新版。
/sbin/sv stop apviz
sleep 2
# 应无输出；若仍有 pid，先查清占用者（不要强杀未知进程）
grep -l 'libApVizGodot\|ap_visualization' /proc/[0-9]*/maps 2>/dev/null || echo NO_HOLDERS

apv_clear_both || { echo 'STOP：旧层未清净，保留输出，勿继续。' >&2; false; }
apv_stock || { echo 'STOP：清完后不是原版哈希，先查清。' >&2; false; }

 3  上传新文件（PC 执行，scp -O，端口 2222）
 ----------------------
# scp -O -P 2222 -i <key> libApVizGodot.so.1.0.0 root@<车机IP>:/var/car-menu/libApVizGodot.new
# scp -O -P 2222 -i <key> ap_visualization.zip root@<车机IP>:/var/car-menu/ap_visualization.new

# 车上落位（必须在第 2 节已清空后）
[ -f $CA ] && cp -f $CA $CA.old
[ -f $CZ ] && cp -f $CZ $CZ.old
mv -f $NA $CA && chmod 644 $CA
mv -f $NZ $CZ && chmod 644 $CZ
stat -c '%s %n' $CA $CZ          # 期望 2627856 / 162966704
printf '%s  %s\n' "$NEW_LIB" $CA | sha256sum -c -
printf '%s  %s\n' "$NEW_ZIP" $CZ | sha256sum -c -

 4  绑定（普通 mount --bind）
 ----------------------
mount --bind $CA $A &&
mount -o remount,bind,exec,nosuid,nodev $A &&
mount --bind $CZ $Z &&
na=$(apv_layers "$A" libApVizGodot.patch) &&
nz=$(apv_layers "$Z" ap_visualization.patch) &&
echo "layers: lib=$na zip=$nz" &&
test "$na" = 1 && test "$nz" = 1
stat -c '%d:%i %n' $CA $A $CZ $Z
sha256sum $A $Z                  # 期望 NEW_LIB / NEW_ZIP

 5  重启 apviz 并核对
 ----------------------
/sbin/sv restart apviz
sleep 5
/sbin/sv status apviz; pidof godot
sha256sum $A $Z
# 关键字节（新库保留旧补丁 + 新版 gold hook）
od -An -tx1 -j 1439984  -N 12 $A | tr -d ' \n'; echo   # b80000803f660f6ec0c39090
od -An -tx1 -j 1473216  -N 5  $A | tr -d ' \n'; echo   # c5f857c090
od -An -tx1 -j 1607408  -N 7  $A | tr -d ' \n'; echo   # e85e6c0f009090（新版 gold hook）
od -An -tx1 -j 2251260  -N 6  $A | tr -d ' \n'; echo   # 909090909090
od -An -tx1 -j 1478682  -N 2  $A | tr -d ' \n'; echo   # 9090
od -An -tx1 -j 1478749  -N 2  $A | tr -d ' \n'; echo   # 9090
P=$(pidof godot | awk '{print $1}'); grep -o 'libApVizGodot[^ ]*\|ap_visualization[^ ]*' /proc/$P/maps | head -2

 6  画面确认（人工）
 ----------------------
  · 普通 AP 车道有稳定灰底：本车道 0.34、侧车道 0.20×侧权重（权重 0.60 时 0.12）
  · 相邻/本车道线出现与退出平滑（出现 0.240s、退出 0.180s 缓动），不再突然跳变
  · 双黄线仍只有一笔黄色 #E5A900；200m 动态衰减保留
  · 弯道、左右点列不同步、单边缺失时灰底不闪、不断裂（测试覆盖 6cm、9m、3:2、
    部分重叠、不重叠、弯道切向、两侧连续补线、双线强度、淡出回转、驻车、输入失效）

 7  回退
 ----------------------
# 7.1 回到原版（多层清干净 + 校验原版 + 重启 apviz）
apv_restore_stock || { echo 'STOP：保留以上错误及当前挂载记录，勿继续。' >&2; false; }

# 7.2 回到旧合并版（仅当 .old 是旧合并版）
# apv_clear_both
# test -f $CA.old && test -f $CZ.old || { echo '缺 .old 备份'; false; }
# mv -f $CA.old $CA; mv -f $CZ.old $CZ
# mount --bind $CA $A && mount -o remount,bind,exec,nosuid,nodev $A && mount --bind $CZ $Z
# /sbin/sv -w 15 restart apviz && sleep 5 && /sbin/sv status apviz

 8  注意 / 坑
 ----------------------
 · 禁止先用 mv 覆盖正在被旧挂载引用的 $CA/$CZ；必须先清层、校验原版、再 mv。
 · 不要用 umount -l 处理多层；统一用 apv_pop 逐层普通卸载并核对层数每次 -1。
 · 卸载只接受来源 /car-menu/xxx.patch 或 /car-menu/xxx.patch//deleted 且设备
   与 /var 一致的层；未知来源/不同设备时 apv_layers 返回失败，停止。
 · $A 的 remount 必须带 exec，否则 Godot 加载库失败。
 · 不写 /usr 原件，只操作 /var/car-menu 副本 + bind；重启后挂载消失。
 · 已知限制：超过 64 点/64 段底色的数据仍可绘制，但缺失时可能直接消失；
   不做跨形状轨迹预测；整体消失可能短暂显示上一帧形状。
 · 测试范围：离线 QEMU/函数测试通过，未运行完整 Godot GUI，未实车验证。
