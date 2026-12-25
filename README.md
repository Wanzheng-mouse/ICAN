# ICAN · 一言造厂（无人仓生成与进化平台）

基于自然语言需求输入、参数化黄金样板与 3D 数字孪生仿真的无人仓规划、验证与方案进化平台。

## 目录结构

```text
ICAN/
└── A Factory Built with a Single Word/
    ├── apps/web/              # React + TypeScript + Vite 前端（Three.js 3D 仿真、Konva 编辑器）
    ├── services/api/          # FastAPI + SQLAlchemy 后端（仿真引擎、交通调度、NSGA-II 进化、AI 分析）
    ├── packages/              # 共享契约（contracts）与演示数据（mock-data）
    ├── blender_assets/        # Blender 参数化 3D 模型生成脚本（AGV / 机械臂 / 工位 / 充电桩）
    ├── docs/                  # 架构设计、API 契约与开发文档
    ├── scripts/ & tools/      # 启动脚本与数据库维护工具
    └── docker-compose.yml     # 容器编排配置
```

## 核心功能

- **一言造厂**：自然语言需求输入 + Agnes AI 结构化分析，确认假设后基于黄金样板一键生成候选方案。
- **场景编辑器**：2D 画布拖拽编辑、滚轮缩放、自定义组件、自动布局、实时校验与乐观锁保存。
- **3D 数字孪生仿真**：真实后端驱动的实时仿真（`WebSocket`），支持多 AGV 优先级防死锁调度、节点预约自动清理、工位排队泊位与机械臂联动、作业/排队状态徽标。
- **智能编排**：实时查看运行任务、设备状态、策略参数与事件流。
- **方案进化**：基于 **NSGA-II** 的多目标参数搜索与 AI 诊断总结，对比基线与最优方案。
- **资源 / 帮助 / 报告 / 账户中心**：黄金样板与 3D 模型资源库、使用文档与接口自检、运行报告回放、登录注册与邮箱重置密码。

## 首次拉取：环境配置与启动

环境要求：**Node.js 18+**、**npm 8+**、**Python 3.10+**。

### 1. 启动后端（FastAPI）

```powershell
cd "A Factory Built with a Single Word/services/api"
python -m venv ..\..\.venv
..\..\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 首次运行需复制环境变量模板（按需填入自己的 Agnes API Key）
copy .env.example .env

python -m uvicorn app.main:app --reload --port 8000
```

> `.env` 关键配置项（勿提交至 Git）：
> - `ICAN_AGNES_API_KEY`：Agnes 大模型密钥（留空时自动降级为规则分析）
> - `ICAN_LLM_MODEL`：默认 `agnes-3.0-flash`

### 2. 启动前端（Vite）

另开一个终端：

```powershell
cd "A Factory Built with a Single Word"
npm install
npm run dev
```

### 3. 访问地址

- 前端工作台：<http://localhost:5173>
- 后端健康检查：<http://127.0.0.1:8000/api/v1/health>
- Swagger 接口文档：<http://127.0.0.1:8000/docs>

## 常用校验命令

```powershell
# 前端
cd "A Factory Built with a Single Word/apps/web"
npx tsc --noEmit
npx vitest run
npm run build

# 后端
cd "A Factory Built with a Single Word/services/api"
..\..\.venv\Scripts\python.exe -m pytest tests -q
```
