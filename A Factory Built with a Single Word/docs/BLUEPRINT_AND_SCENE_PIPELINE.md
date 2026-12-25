# BLUEPRINT_AND_SCENE_PIPELINE — 方案与场景流水线

## 流程

```
RequirementVersion（APPROVED）
 → POST /projects/{id}/blueprints/generate（规则确定性生成，AI 可替换）
   → WarehouseBlueprintVersion（DRAFT）
 → POST /blueprints/{id}/validate（BlueprintValidator 2D 几何）
   → VALID / INVALID（8 类错误码）
 → POST /blueprints/{id}/approve（仅 VALID 可 APPROVED）
 → POST /blueprints/{id}/compile（SceneCompiler 确定性编译 → SceneModel + 缓存）
 → POST /blueprints/{id}/apply-scene（落库 Scenario + navigation_graph + 溯源）
 → 创建仿真 → TaskPlan → 审阅 → Preflight → 启动
```

## Blueprint Schema
warehouseBoundary / zones（10 类）/ racks / aisles（ONE_WAY|TWO_WAY）/ stations /
workcells（waitPoint/dockPoint/exitPoint/safetyZone/conveyorId/capacity）/
chargingStations / parking / maintenance / buffers / doors / restrictedZones /
navigationHints / deviceRecommendations

## BlueprintValidator（错误码）
RACK_OVERLAP / AISLE_TOO_NARROW / WORKCELL_OUT_OF_BOUND / NO_PATH_TO_OUTBOUND /
TURN_RADIUS_VIOLATION / CHARGER_UNREACHABLE / FIRE_EXIT_BLOCKED / DOCK_INVALID /
RESTRICTED_VIOLATION / ZONE_OUT_OF_BOUND / BOUNDARY_INVALID

## SceneCompiler（确定性）
- 输入：Approved Blueprint + physical_units（1:1 米制）
- 输出：SceneModel（sceneId/physicalScale/bounds/zones/racks/rackSlots/stations/
  workcells/devices/buffers/navigationGraph/renderConfig/sceneHash）
- 同 blueprint_hash 重复编译结果一致（SceneModelCache 验证）
- AI 不生成 Three 代码：坐标/布局/实体 ID 全由 Compiler 生成

## NavigationGraphCompiler
- 节点：网格点（避开 RESTRICTED 与货架包络）
- 边：direction/length/speedLimit/capacity/clearance/turnPenalty/zoneType
- ONE_WAY 通道 → 单向边（写入 edge 本身）；无对角边；BFS 真实路径
- graph_hash：Blueprint 变化 → 重新计算 → TaskPlan stale

## 保存链（编辑器修改）
Editor Patch → Blueprint Validation → New BlueprintVersion → Scene Compile →
Graph Compile → graph_hash 更新 → TaskPlan stale（禁止只改 Three 不落 Domain）

## 验收
- 无重叠/通道合法/Workcell 合法/Graph 连通 ✓
- aisle=0.5m → INVALID ✓
- 同 hash 重复编译一致 ✓
- 单向边存在 + 无对角边 + BFS 路径 ✓
