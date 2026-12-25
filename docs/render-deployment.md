# Render 只读展示部署

部署规格见根目录 render.yaml；服务 sentinel-security-rag，Docker，Free，Oregon，健康检查 /api/health。源码仍按 frontend/、backend/、pipelines/、database/ 分离。为降低配置成本，首版将编译后的前端和独立 API 放进同一容器，通过同域提供访问，未改成本地开发脚手架。

## 数据与权限

- database/snapshots/library.sqlite3.gz 是已核验总库的只读压缩快照，不含 PDF 或密钥；对应 JSON 记录压缩/解压哈希、处理批次、表计数。
- 生成：`uv run python -m pipelines.deployment.snapshot export`，会核对总库报告哈希和 110 份本地 PDF 哈希。新数据应先完成采集、清洗核验并重建总库，再导出快照。
- 构建镜像时恢复快照；已有不同数据库时拒绝覆盖。重启不依赖临时磁盘的历史写入。
- Docker 镜像不包含原始 PDF。缺少本地 PDF 时，仅在 REMOTE_PDF_ENABLED=true 的部署中按登记的官方 URL 读取。限制 HTTPS 厂商域名、逐跳重定向、大小与时间，检查 PDF 签名和采集时 SHA-256。官方文件变化时明确报错，不混入新版本。
- 原件最多 48 MiB 进程内缓存，重启后可丢弃；不写入 raw/，不改变原件或清单。
- 部署入口只注册资料查询接口，不暴露 /documents、/compatibility 等写入接口。旧 /search 路由的服务器公共模型生成继续关闭，CHAT_API_KEY 留空。新 /ask 仅接受用户自己的会话 Key，固定调用官方 DeepSeek；限流和调用范围见 deepseek-api.md。构建镜像时运行 `pipelines.retrieval`，由只读快照生成独立的 TF-IDF 页索引。无需外部嵌入服务。PostgreSQL 稠密向量原型与候选切分保持独立。

## 在 Render 开通

1. 登录 https://dashboard.render.com/ 。
2. 用 Blueprint 从公开仓库 https://github.com/CaptSteven/building-security-rag 读取根目录 render.yaml；确认只创建一个 Free Web Service，不创建付费数据库或磁盘。
3. 或选择 New → Web Service → Public Git Repository，填写仓库 URL，分支 main、语言 Docker、Dockerfile Path ./Dockerfile、实例 Free、健康检查 /api/health。其余环境变量按 render.yaml 设置。
4. 等待构建和部署成功，记录平台实际分配的 *.onrender.com URL，不能根据服务名猜测已经上线。
5. 验证 110 份 / 1,888 页统计、原始与清洗文本检索、PDF 原件页码定位、质量清单导出。测试官方原件不可访问时的错误提示。

首次部署需要 Render 账户。若出现新协议、验证码或信用卡验证，由账户所有人操作；不要升级付费方案绕过。免费服务闲置 15 分钟休眠、重新唤醒需等待。

## 本地生产入口验证

```bash
npm --prefix frontend ci
npm --prefix frontend run build
uv run python -m pipelines.deployment.snapshot restore
uv run python -m pipelines.retrieval
REMOTE_PDF_ENABLED=true uv run uvicorn security_rag.deployed_app:create_app --factory --host 127.0.0.1 --port 8010
# 完整容器验证（需要 Docker Hub/GHCR 网络可用）
docker build -t sentinel-security-rag:render .
docker run --rm -p 10000:10000 sentinel-security-rag:render
```

来源：[Docker 部署](https://render.com/docs/docker)、[Blueprint 配置](https://render.com/docs/blueprint-spec)、[免费限制](https://render.com/docs/free)。

容器通过 SECURITY_RAG_ROOT=/app 明确指定运行根目录；打包安装时不能依赖 site-packages 文件层级推导工作区。

## 已上线记录（2026-10-29）

- URL：https://sentinel-security-rag.onrender.com/
- Render Service：srv-dbhfu6o473hc739sultg；Free / Oregon；无付费磁盘和数据库。
- 成功部署：dep-dbhfv3lg1s2s73a018h0；代码提交 de9d23d7eee58947aebcf8a5beac01fa0b2d03a7。
- 首次部署健康检查 503，已取消；修复打包安装后的根目录解析后重新构建并上线。
- 云端检查：健康 200，110 份 / 1,888 页，两层 OSDP 查询各 6 条证据，核验 CSV 550 行，抽查 PDF 哈希一致。详见 reports/deployment/render_20261029/cloud-verification.json。
- 以 Public Git Repository 导入并手动部署。未连接 GitHub App；后续 push 不保证触发自动部署，更新时在 Dashboard 使用 Manual Deploy → Deploy latest commit。

## DeepSeek 接入更新

设置页支持用户自己的会话 Key，/ask 启用有引用的回答；后端仍不提供写入数据库管理接口，未开放 PostgreSQL 稠密向量查询。服务不需要配置或公布公共 DeepSeek Key。

DeepSeek 版本已于 2026-10-29 部署成功：提交 cdfc51c2def659f97c86090a1954153c3c346bd0，部署 dep-dbhv6hoae00c739uhm1g。线上健康检查 200，/ask 和 /deepseek/check 无 Key 返回 401，无证据请求确认跳过生成。真实付费生成尚待用户在页面输入有效 Key 后验收，详见 reports/development/deepseek_20261029/verification.json。

## 页级混合检索上线记录

Render 免费服务已部署 [5975cdd](https://github.com/CaptSteven/building-security-rag/commit/5975cdd77fca2e4019ae73ece602cfd08084d227)。构建阶段从资料快照生成 104 份资料、1,848 页的 TF-IDF 索引。健康检查返回 200。

公网实测 A1601 的 ONVIF 问题，第一条证据含 Profile C 和 Profile A，原件跳到第 2 页。另对照了带筛选的门禁问题、摄像机视场角问题和价格问题。三次请求的来源编号、页码、字符区间及哈希均与本地一致。未发起付费生成。详见[部署和验证记录](../reports/deployment/render_5975cdd/cloud-verification.json)。

## 2026-12-25 检索、度数断行和资料库交互修复

Render 已部署 [939a9d3](https://github.com/CaptSteven/building-security-rag/commit/939a9d3b8923d7bd58c152c7bc39e7fb36f584aa)。公网资料库哈希与本地部署快照一致。8 个问题复测了未收录型号、询价、视场角、门禁协议和系列型号，每条返回的证据均核对页哈希与字符区间。

在公网浏览器中连续翻页，加载期间显示的数据范围仍与旧列表一致，前后翻页按钮暂时禁用。门禁参数表筛选 A1210 后显示 2 份，线上 CSV 与本地浏览器实际下载文件的哈希一致。全量清单 110 份，核验清单 564 页。未调用付费生成。

[线上复测数据](../reports/deployment/render_939a9d3/cloud-verification.json) · [本地回归记录](../reports/ui/repair_20261225/README.md) · [清洗明细](../reports/processing/cleaning_20261225T171130Z/degree-review.json)
