# ProtInsight

An open-source bioinformatics platform for protein sequence analysis, functional annotation, structure prediction and visualization.

ProtInsight 以一个蛋白质分析任务为中心，让序列、功能注释、三维结构、综合报告、二级结构和亚细胞定位各自拥有独立的入口。当前版本提供 Dashboard、序列分析、参考数据库功能注释、交互式三维结构分析、二级结构分析、亚细胞定位分析及综合报告导出。任务和分析产物保存在 SQLite 中。

## 界面预览

工作台各页面共享交互方块网格和固定在右上方的蛋白丝带背景。蛋白丝带每 60 秒逆时针旋转一圈，半透明卡片让背景透出。桌面侧栏展开时显示金属质感的 ProtInsight 字标，收起时显示同款首字母 P。

![ProtInsight Dashboard，展开侧栏](docs/screenshots/dashboard.png)

<details>
<summary>查看收起侧栏的界面</summary>

![ProtInsight Dashboard，收起侧栏](docs/screenshots/dashboard-collapsed.png)

</details>

## 本地启动

需要 Python 3.12+、uv、Node.js 24+ 和 npm。Windows 用户可以双击 [start.bat](start.bat) 安装所需依赖并打开工作台，也可从仓库根目录在两个终端分别运行以下命令。三维查看需要支持 WebGL 的浏览器。

**终端 1 · API**

```powershell
cd backend
uv sync --locked
uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**终端 2 · 前端**

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

macOS 和 Linux 将 `npm.cmd` 写作 `npm`。打开 [本地工作台](http://127.0.0.1:5173/)，在 Dashboard 输入一条蛋白质序列并创建任务。导航链接保留 `?task=<任务 ID>`，刷新或直接打开带任务 ID 的模块链接时，从数据库恢复同一任务。

默认数据库文件位于 `backend/data/protinsight.sqlite3`。可通过 `PROTINSIGHT_DB_PATH` 指定其他 SQLite 文件。前端在开发和本地预览时将 `/api` 代理到 `http://127.0.0.1:8000`，可通过 `PROTINSIGHT_API_TARGET` 覆盖目标。后端默认绑定回环地址，用于本机单用户开发。

## 部署

生产模式由 FastAPI 在同一地址提供已构建的 React 页面和 API。直接打开 `/structure`、`/report` 等路径可恢复页面，版本化静态资源启用长期缓存。SQLite 使用 WAL，可在写入分析结果时继续提供读取。 [GitHub Pages 的服务端语言说明](https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site)

### 使用 GitHub Release 镜像

从 [ProtInsight v0.1.0](https://github.com/Franklin7023/ProtInsight/releases/tag/v0.1.0) 获取 `protinsight-v0.1.0-linux-amd64.tar.gz` 和同名 `.sha256` 文件。镜像包含前端、FastAPI、ReportLab 字体、DSSP 与其所需的化学组分字典，目标平台为 Linux x86-64。 [wwPDB 数据使用政策](https://www.wwpdb.org/about/usage-policies)

```sh
sha256sum -c protinsight-v0.1.0-linux-amd64.tar.gz.sha256
docker load --input protinsight-v0.1.0-linux-amd64.tar.gz
docker run --name protinsight -d -p 127.0.0.1:8000:8000 -v protinsight-data:/data protinsight:v0.1.0
```

打开 [应用](http://127.0.0.1:8000/) 和 [API 文档](http://127.0.0.1:8000/docs)。Windows PowerShell 可用 `Get-FileHash -Algorithm SHA256` 核对压缩包。需要从源码构建时，在项目根目录运行 `docker build -t protinsight:v0.1.0 .`。持久卷 `protinsight-data` 保存任务、SQLite 数据库及其分析产物，升级容器时继续挂载同一卷。容器进程使用 UID `10001`，采用宿主机目录挂载时需要给该 UID 写权限。

GitHub Actions 在 Windows 与 Linux 运行后端测试，在 Linux 检查前端构建与依赖，然后启动容器进行冒烟测试。推送 `vX.Y.Z` 标签，或将标题为 `release: vX.Y.Z` 的版本发布提交推送到 `main`，可请求创建 Release。版本需与前端包声明一致。全部检查通过后，工作流会将压缩镜像和 SHA-256 文件上传到 GitHub Release。

### 无 Docker 的同源运行

从仓库根目录在 PowerShell 执行：

```powershell
Push-Location frontend
npm.cmd ci
npm.cmd run build
Pop-Location
$env:PROTINSIGHT_WEB_ROOT = (Resolve-Path ./frontend/dist).Path
Set-Location backend
uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000
```

可用 `PROTINSIGHT_DB_PATH` 指定本地 SQLite 路径。DSSP 的本地安装选项见[二级结构](#二级结构)。远程部署需要可运行容器的主机及持久卷，通过反向代理提供域名与 TLS。数据库查询和参考三维预测还需要访问对应的上游服务。

## 页面路由

| 路径 | 页面 |
| --- | --- |
| `/` | Dashboard、任务创建与当前任务 |
| `/sequence` | 蛋白质序列分析 |
| `/annotation` | 蛋白质功能注释 |
| `/structure` | 三维结构预测与可视化 |
| `/report` | 综合分析报告 |
| `/secondary-structure` | 蛋白质二级结构预测 |
| `/localization` | 蛋白质亚细胞定位预测 |
| `/settings`、`/about` | 桌面侧栏偏好与项目说明 |

部署静态前端时，页面路由需要回退到 `index.html`，`/api` 走后端反向代理。

## 蛋白质序列分析

在 [序列分析页](http://127.0.0.1:5173/sequence) 粘贴序列或上传单条 FASTA。已从 Dashboard 建立的任务可直接通过侧栏打开。序列页会自动计算当前任务的指标并保存结果，重复访问时读取已保存的结果。

- 文本和 FASTA 支持大小写和换行。服务端去除空白，并验证 20 种标准氨基酸，单条上限为 10,000 个残基。FASTA 使用 UTF-8，支持 BOM，单文件上限为 1 MiB。导入会保留完整标题与 FASTA ID。
- Biopython ProtParam 计算序列长度、20 种氨基酸的计数与比例、基于平均原子质量的理论分子量、理论 pI、Kyte–Doolittle GRAVY、不稳定指数及 F/W/Y 的比例。
- 页面显示理化性质卡片、组成柱状图、比例环图、明细表和带 1-based 编号的序列。结果附有 Biopython 版本和计算时间，API 保留数值精度，页面显示至多两位小数。

## 蛋白质功能注释

创建分析任务后，打开同一任务的功能注释页，输入或确认 UniProtKB accession。UniProt 格式的 FASTA 标题可预填 accession。当前查询使用 6 位或 10 位 accession 对应的参考记录。

- 后端向 UniProtKB 与 InterPro 发起按 accession 的查询。输入序列保留在本机，用于分别与两库的参考序列逐字符比较。可靠的坐标使用从 1 开始、两端均包含的区间，保留不连续片段。
- 页面展示家族、结构域、数据库已有的保守与功能位点、相关数据库和 GO 明细。GO 分类按唯一 GO ID 计数，保留 UniProtKB 提供的证据与引用。
- 查询成功后，结果保存当前任务的序列哈希、数据库版本和查询时间。InterPro 缺少记录或序列不同步时，可查看经过校验的 UniProtKB 注释。上游查询失败时，可继续查看已保存的结果。

可用人碳酸酐酶 II 的 UniProtKB 参考 FASTA（P00918）验收结构域与保守位点。当前工作流使用已收录的数据库结果。InterProScan 作业提交需有效联系邮箱，本轮仅核实参数端点。 [P00918](https://www.uniprot.org/uniprotkb/P00918/entry) · [InterPro API](https://interpro-documentation.readthedocs.io/en/latest/api.html) · [Job Dispatcher 使用规则](https://ebi-biows.gitdocs.ebi.ac.uk/documentation/webservices/)

## 三维结构

选择分析任务后打开 [三维结构页](http://127.0.0.1:5173/structure)。所有来源保存到同一任务，可在已保存结构列表切换。

- **AlphaFold DB** 按 UniProt accession 获取预计算模型，对照任务序列核验残基映射。可从数据库提供的 PDB、mmCIF 格式中选择，并读取原始 pLDDT 和 PAE。 [AlphaFold DB](https://alphafold.ebi.ac.uk/) · [可信度说明](https://alphafold.ebi.ac.uk/faq)
- **实时 ESMFold** 当前可提交人血红蛋白 α 链 P69905 的公开参考任务。服务核对公开参考序列后提交，记录排队、运行、完成或失败状态。Cα B-factor 按实测的 ESM Atlas v1 口径从 0–1 换算为 0–100。 [UniProtKB P69905](https://www.uniprot.org/uniprotkb/P69905/entry) · [ESMFold 官方项目](https://github.com/Biohub/esm-archive)
- **上传 PDB/mmCIF** 可查看首个模型。上传文件上限为 8 MiB，首个模型上限为 100,000 个原子。普通上传文件的 B-factor 按原义保留。
- 查看器支持 Cartoon、Surface、Stick、Sphere、旋转缩放平移、视角复位、按链和残基等着色，以及残基选择、文件下载。PAE 热图按原始矩阵绘制，最多展示 1,400 残基并限制源文件为 8 MiB。 [3Dmol.js](https://3dmol.csb.pitt.edu/doc/index.html)

结构任务状态保存于 SQLite。实时参考任务由本地 API 进程执行，进程中断后，超过 3 分钟的未完成任务可重新提交。

## 二级结构

在 [二级结构页](http://127.0.0.1:5173/secondary-structure) 打开已有任务，选择序列预测或坐标提取。页面提供 H（α-螺旋）、E（β-折叠）、C（无规卷曲）的彩色轨道、可选择的残基以及数量和比例。结果按任务和来源保存在 SQLite 中。

- **S4PRED 1.2.4 序列预测**读取人血红蛋白 α 链 P69905 的预计算预测及模型概率。应用按完整序列匹配参考结果。项目中的 `.ss2` 使用作者发布的五模型权重和源码 `7f309dfc9a8155efdf30113fb4cb0affb40aeb7e`，在 CPU 上对公开 FASTA 运行生成。权重压缩包 SHA-256 为 `6a91e887c01bac41b11249ae098fe0d43bcb9e3e15c746758a24a3299fe20283`。运行应用只需预计算结果文件。 [UniProt 参考 FASTA](https://rest.uniprot.org/uniprotkb/P69905.fasta) · [S4PRED 官方项目](https://github.com/psipred/s4pred) · [S4PRED 论文](https://doi.org/10.1093/bioinformatics/btab491)
- **DSSP 4 坐标提取**在本地分析当前任务选中结构的首个模型，支持上传或已保存的 PDB/mmCIF。已有任务坐标映射时沿任务序列展示，其他情况下使用原始链、残基编号和插入码。展示类别为 H/G/I → H，E/B → E，T/S/P 和无规则结构 → C，详情保留 DSSP 原始代码。灰色位置表示未归类，百分比按已归类残基计算。 [DSSP 4 论文](https://doi.org/10.1002/pro.70208)

坐标提取需要 `mkdssp` 4.x。在项目根目录用 Conda 安装到项目的本地数据目录后，后端可自动发现它。

```powershell
conda create --prefix ./backend/data/dssp --override-channels -c conda-forge dssp=4.6.1
```

也可使用 PATH 中的 `mkdssp`，或在启动后端前令 `PROTINSIGHT_MKDSSP` 指向可执行文件。已有坐标提取结果仍可在未配置 DSSP 的环境中读取。

## 亚细胞定位

打开[亚细胞定位页](http://127.0.0.1:5173/localization)。页面提供模型预测和数据库定位证据两个面板，空状态会说明当前任务可用的来源。

- **DeepLoc 2.1** 面向真核蛋白，可输出多个定位标签。页面对十个区室的模型概率排序，并高亮模型报告的定位。当前提供两个全长序列完全匹配的人源参考预测。Q8N2Z9（CENP-S）对应 `TCONS_00000245`，P0CK97（SLC35E2A）对应 `TCONS_00003962`。概率和标签来自 IsoformSwitchAnalyzeR 发布的 DeepLoc 2.1 示例 CSV。两个转录本均用同一提交中的 GTF 和核苷酸 FASTA 重建 CDS 翻译，并用逐残基示例文件和对应 UniProtKB 序列确认完全匹配。来源数据提供概率、定位和膜结合标签。 [DeepLoc 2.1 论文](https://doi.org/10.1093/nar/gkae237) · [发布的预测 CSV](https://github.com/bioc/IsoformSwitchAnalyzeR/blob/af9cce8b847cd416b6ed4fece548aeea41bcd589/inst/extdata/deeploc21.csv)
- **UniProtKB** 按 accession 查询，核对参考序列后保存数据库的定位术语、异构体、拓扑、朝向、定位备注和证据。空结果表示相应条目缺少专门的亚细胞定位注释。 [UniProtKB 定位注释说明](https://www.uniprot.org/release-notes/subcellular_location)

可导入 [Q8N2Z9 FASTA](https://rest.uniprot.org/uniprotkb/Q8N2Z9.fasta) 或 [P0CK97 FASTA](https://rest.uniprot.org/uniprotkb/P0CK97.fasta) 体验模型结果。预计算结果从项目内的数据文件读取。数据库查询使用 accession，并在本地比对序列。

## 综合分析报告

打开[报告页](http://127.0.0.1:5173/report)查看当前任务的基本信息、序列组成及理化性质、结构域与 GO、三维结构和可信度、二级结构及亚细胞定位。报告按当前任务读取已保存记录和适用的预计算数据。各部分显示实际来源与可用状态，导出时重新读取一个一致的 SQLite 快照。

- **PDF** 使用 ReportLab 生成 A4 文档，附来源、表格、氨基酸分布图、pLDDT 分布、PAE 概览及适用的预测图。简体中文字体嵌入 PDF。字体为 Google Fonts 的 Noto Sans SC，基于提交 `a85815a42757630ce188fdad368c2dfc444d4773` 的可变字体生成 400 级静态实例。 [ReportLab](https://docs.reportlab.com/reportlab/userguide/ch3_fonts/) · [Noto Sans SC](https://github.com/google/fonts/tree/a85815a42757630ce188fdad368c2dfc444d4773/ofl/notosanssc)
- **JSON** 使用版本为 `1` 的报告结构，保留规范化序列、来源、证据、逐残基记录和定量结果。PAE 原始矩阵通过 `matrix_url` 从对应结构读取，报告热图使用区间均值。
- **FASTA、PDB 和 mmCIF** 提供任务序列及每个结构的已保存格式，可独立下载。

## API

| 请求 | 行为 |
| --- | --- |
| `GET /api/health` | 存储可用时返回 `{"status":"ok"}`，存储查询失败时返回 503 |
| `POST /api/v1/tasks` | 接收 JSON 序列及可选元数据，返回 201、任务详情和 `Location` |
| `POST /api/v1/tasks/fasta` | 接收 multipart 的 `file` 和可选 `name`，验证后创建任务并返回 201 |
| `GET /api/v1/tasks/{task_id}` | 按 UUID 恢复任务，找不到时返回 404 |
| `POST /api/v1/tasks/{task_id}/sequence-analysis` | 对当前任务运行序列分析，已存在时返回同一结果 |
| `GET /api/v1/tasks/{task_id}/sequence-analysis` | 读取已保存的分析结果，任务存在但尚未分析时返回 `null` |
| `POST /api/v1/tasks/{task_id}/functional-annotation` | 接收 JSON accession，核对参考序列后查询并保存注释 |
| `GET /api/v1/tasks/{task_id}/functional-annotation` | 读取已保存的注释，任务存在但暂无注释时返回 `null` |
| `GET /api/v1/tasks/{task_id}/structures` | 读取该任务的结构产物和最近一次参考预测状态 |
| `POST /api/v1/tasks/{task_id}/structures/alphafold` | 按 accession 查询数据库已有结构 |
| `POST /api/v1/tasks/{task_id}/structures/upload` | 接收 multipart 结构文件，解析并保存 |
| `POST /api/v1/tasks/{task_id}/structures/esmfold` | 提交 P69905 参考预测 |
| `GET /api/v1/tasks/{task_id}/structures/predictions/{job_id}` | 查询预测状态 |
| `GET /api/v1/tasks/{task_id}/structures/{artifact_id}/files/{format}` | 获取对应 PDB 或 mmCIF 文件 |
| `GET /api/v1/tasks/{task_id}/structures/{artifact_id}/pae` | 获取已保存的 PAE 矩阵 |
| `GET /api/v1/tasks/{task_id}/secondary-structure` | 获取参考序列匹配状态、DSSP 版本和当前任务的结构列表 |
| `GET` / `POST /api/v1/tasks/{task_id}/secondary-structure/s4pred` | 读取已保存结果或载入匹配的参考预测 |
| `GET` / `POST /api/v1/tasks/{task_id}/secondary-structure/dssp/{artifact_id}` | 读取已保存的结果或对指定结构运行 DSSP 坐标提取 |
| `GET /api/v1/tasks/{task_id}/localization` | 读取参考预测的匹配结果和已保存的定位注释 |
| `POST /api/v1/tasks/{task_id}/localization/annotation` | 接收 JSON accession，验证参考序列后查询及保存 UniProtKB 定位注释 |
| `GET /api/v1/tasks/{task_id}/report` | 读取与任务关联的综合报告数据 |
| `GET /api/v1/tasks/{task_id}/report/{format}` | 以附件下载 `pdf`、`json` 或 `fasta` |

[本地 OpenAPI 文档](http://127.0.0.1:8000/docs) 包含完整契约。创建任务的 JSON 还可提供 `name`、`fasta_header`、`accession`、`organism`。

## 架构

- `frontend/src` 放置 React Router 路由、页面组件、类型化 API 客户端和主题样式。共享任务上下文从 URL 中读取任务 ID，任务内容由后端提供。桌面侧栏偏好保存在当前浏览器。
- `backend/app/main.py` 提供 FastAPI 应用与入口。应用工厂允许为开发和测试指定不同的 SQLite 文件。
- `backend/app/domain` 定义 `AnalysisTask`。任务保存规范化序列、SHA-256、元数据和创建时间。新序列会创建新任务。
- `backend/app/services/sequence.py` 调用 Biopython 解析 FASTA 并计算序列统计。
- `backend/app/services/annotation.py` 规范化 UniProtKB 与 InterPro 响应，校验序列并保留坐标和证据。
- `backend/app/services/structure.py` 核对结构来源、解析首个分子模型，并分别保存文件及其可信度数据。
- `backend/app/services/secondary.py` 加载参考预测，并将 DSSP 的结构分配映射回原始链和残基编号。
- `backend/app/services/localization.py` 按完整序列读取参考预测，复用 UniProtKB 序列校验并保留数据库定位证据。
- `backend/app/services/report.py` 汇总报告快照、计算可信度概览并生成 FASTA。`report_pdf.py` 负责 PDF 排版与图表。
- `backend/app/storage` 维护 SQLite 读写。序列分析及参考数据库注释按任务 ID 保存，后续页面可按同一任务读取。
- 后续 Provider 通过独立接口接入数据库或模型，结构和功能区间统一映射到 1-based 任务序列坐标。

## 验证

在 `backend` 中运行：

```powershell
uv run --locked python -m unittest discover -s tests -v
```

在 `frontend` 中运行：

```powershell
npm.cmd run build
```

后端测试使用独立 SQLite 文件覆盖输入校验、序列分析、注释和结构可追溯性、结构文件访问、可信度来源、二级结构残基映射、定位参考序列匹配、报告文件导出、任务隔离及重启恢复。前端构建检查应用的 TypeScript 代码。

生产冒烟测试使用从隔离数据库启动的实例，验证同源路由、资产缓存、序列分析、参考预测、DSSP 及原始文件和报告下载。在项目根目录对测试实例运行 `python scripts/smoke.py http://127.0.0.1:8000`。PDB 测试样本为 AlphaFold DB 的人血红蛋白 α 链 `AF-P69905-F1` v6，Gzip 压缩后保留原始字节。 [AlphaFold DB 条目](https://alphafold.ebi.ac.uk/entry/P69905) · [数据使用条款](https://alphafold.ebi.ac.uk/assets/License-Disclaimer.pdf) · [AlphaFold 方法论文](https://doi.org/10.1038/s41586-021-03819-2)

## 工作台视觉来源

`frontend/src/assets/protein-ribbon.webp` 由内置 ImageGen 生成并转换为 WebP，是共享工作台背景中的蛋白质概念插图。三维结构分析页的结构数据来源见[三维结构](#三维结构)。

- 方块网格交互受 Can Tastemel 为 Lambda 首页设计的效果启发。 [Can Tastemel](https://cantastemel.com/)
- 金属字标改编自 React Bits 的 MetallicPaint，随 ProtInsight 应用分发。构建后的应用在 `/react-bits-license.md` 提供该组件的许可。 [React Bits MetallicPaint](https://reactbits.dev/animations/metallic-paint) · [React Bits 许可副本](frontend/public/react-bits-license.md)

## 许可证

项目原创代码使用 [MIT](./LICENSE)。Noto Sans SC 字体使用 [SIL Open Font License 1.1](./backend/app/fonts/OFL-NotoSansSC.txt)。前端构建在 `/third-party-licenses.md` 提供依赖的许可证。报告、测试和参考数据所用的外部数据库与模型结果保留各自的来源和许可，AlphaFold DB 坐标测试样本采用 CC BY 4.0。 [AlphaFold DB 许可](https://alphafold.ebi.ac.uk/download)

<details>
<summary>生成提示词</summary>

> Use case: stylized-concept. Asset: wide dashboard hero illustration. Render a single abstract folded protein ribbon as a luminous glass sculpture with layered coils, folded teal beta ribbons and dark cobalt shadows, scientific visualization mood. Place the ribbon at about 66% of width and center vertically, fully in frame, with generous dark negative space, especially left. Near-black navy #060D13 background feathering to dark at all borders, cyan and electric-blue edge lighting with restrained mint accents, sparse dim particles, crisp material details. The object should read clearly in a wide 2:1 dashboard crop. No text, labels, panels, diagrams, interfaces, globes, logos or watermark. Invented conceptual protein form with no specific biological identity.

</details>
