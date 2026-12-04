# 书刊拼版折手系统

面向印刷厂制版车间的书刊拼版 / 折手计算工具。后端使用 Python 标准库（无第三方依赖），前端使用原生 HTML/CSS/JavaScript + SVG，不依赖 npm 构建。

## 能做什么

- 输入成品开本（内置大度/正度 16K、大/正 32K、A4，也可自定义）、全书页数、上机纸宽高、装订方式。
- 按折法生成每一帖**正面/反面**上每个页码的：
  - 印版坐标 `X/Y` 与页面框宽高（mm）；
  - 旋转角 `0/90/180/270°` 与头脚方向（天头朝上/下/左/右）；
  - 列、行、帖内序号 `q`。
- 支持两类折手：
  - **垂直交叉折**：4P 对折、8P 二折、16P 垂直三折（4×2 页位）；
  - **平行 / 风琴折**：8P 条带、16P 横开风琴折（4×2，页码按列交替 90/270°）。
- 装订配帖：
  - **无线胶订（叠帖）**：按页码顺序拆成 16P 主帖 + 8P/4P 小帖，各帖使用同一折手模板并连续分页；
  - **骑马订（套帖）**：递归实现外层帖包住内层帖的页码嵌套。4 个 4P 帖时自动得到经典 `N+1` 印刷跨页（16P：外帖 `16/1`、`2/15`，…，内帖 `10/7`、`8/9`）；32P 两个 16P 套帖时，外帖为 `1–8、25–32`，内帖为 `9–24`，与车间手册外帖/内帖图一致。
- 页数不是 4 的倍数时自动补空白页；也可关闭自动补白并返回明确错误。
- 骑马订爬移补偿：
  - 按纸厚几何式 `maxCreep ≈ (总页数/4 − 1) × 纸厚 × 2`；
  - 或按克重经验式 `maxCreep ≈ 总页数 ÷ 1600 × 克重`；
  - 可手工覆盖最大爬移量；
  - 按外帖→内帖递进分配，并把页面内容沿各页对应的书脊方向写入 `contentOffsetX/Y`，SVG 中显示位移箭头。
- 网页端提供：
  - 方案总览、工艺校验、配帖条；
  - 正反版 SVG 印版预览（叼口、拉规、折痕、角线、页码方向、爬移箭头）；
  - 坐标表；
  - 可播放/拖动/逐折的折叠模拟，以及 `q → 全局页码 / 正反版` 核对序列。
- 内置常见设备工艺默认值：出血 3mm（图中 `3+3`）、叼口 11.5mm、拖梢 5mm、拉规 8mm、胶订铣背 2mm（`2+2`）；纸张库含 60–250g 常见纸张厚度。

## 运行

```bash
cd /path/to/workspace
./run.sh
# 或指定端口
PORT=8800 ./run.sh
# 或直接运行
python3 server.py --host 127.0.0.1 --port 8791
```

浏览器打开 <http://127.0.0.1:8791/>。默认使用 8791 是为了避开本机已被其他任务占用的 8765；可用 `PORT=8765 ./run.sh` 改回。

> 开发验证时已在 8791 启动服务并完成 Chrome 无头冒烟，地址为 <http://127.0.0.1:8791/>。

## 测试

```bash
python3 -m unittest discover -s tests -v
node --check static/app.js
python3 -m py_compile server.py imposition/core.py
```

测试包含 10 个用例，其中关键校准：

- 16P 垂直交叉折单帖页位/旋转与《平版印刷拼版手册》1-1/1-3 图一致；
- 32P 骑马订两个 16P 外帖/内帖页位图与手册 1-5/1-6 一致；
- 16P 骑马订四个 4P 帖复现经典 printer spreads；
- 200P 胶订拆为 `12×16P + 1×8P`；
- 所有装订/页数组合下全局页码恰好覆盖 `1..totalPages` 一次；
- 平行 16P 页位和 90/270° 朝向正确；
- 小纸幅给出尺寸不足校验；爬移位移方向正确。

浏览器冒烟使用 Chrome DevTools Protocol 加载页面、切换视图、拖动折叠、切换平行折并收集控制台异常，结果为 `CONSOLE_ERRORS []`。

## HTTP API

### `GET /api/presets`

返回开本、上机纸、纸张库和默认参数。

### `POST /api/plan`

请求示例：

```json
{
  "formatPreset": "da16",
  "pageWidth": 210,
  "pageHeight": 285,
  "pageCount": 32,
  "sheetPreset": "dui_da_horizontal",
  "sheetWidth": 889,
  "sheetHeight": 597,
  "binding": "saddle",
  "fold": "cross",
  "signaturePages": 16,
  "paperStock": "80",
  "paperGsm": 80,
  "paperThickness": 0.10,
  "creepEnabled": true,
  "creepMethod": "caliper",
  "padBlanks": true
}
```

返回 `ok=true` 时，核心结果在 `job` 中：

- `chunks`：拆帖页数序列；
- `signatures[]`：每帖的 `plates.A/B[].page/x/y/width/height/rotation/headDirection/contentOffsetX/Y`；
- `fold[]`：折叠操作序列；
- `creep`：爬移公式、最大量和每帖位移；
- `checks[]`：页码覆盖、朝向、纸幅、配帖方式校验；
- `suggestions[]`：工艺提示。

参数错误或页数不能补白时返回 HTTP 422 和 `{ "ok": false, "error": "..." }`。

## 代码结构

```
imposition/
  core.py          # 折手模板、配帖嵌套、坐标几何、爬移、校验（纯 Python）
  __init__.py
server.py          # 标准库 HTTP 服务、静态文件、/api/plan
static/
  index.html       # 工艺表单与结果布局
  styles.css       # 响应式 workshop UI（含深色模式）
  app.js           # fetch、SVG 印版、坐标表、折叠动画
tests/
  test_core.py     # 算法校准与不变量测试
run.sh             # 本地启动脚本
```

## 工艺说明与边界

1. 坐标以印版视图为准：`x` 向右、`y` 向下，叼口在底边；正反版分别按各自印版坐标输出。前端 SVG 直接使用 mm 作为 viewBox 单位。
2. 折手模板中的页位图是已校准的常见设备方案；不同折页机（栅栏折、刀折、M600 轮转机平行折等）的折向、叼口/反叼口、自翻版/正反版工艺可能不同，正式生产前必须用实际纸张做 1:1 dummy，并按机台折页配置核对。
3. 爬移公式用于工艺估算和版面位移；精确补偿应使用实测纸厚、帖数、折页半径和装订机数据，必要时由制版软件按折标/爬移表微调。
4. 当前版本输出 SVG/JSON 与网页预览，尚未直接生成带出血、裁切线、套准标记和 PDF 图层的印刷 PDF；坐标数据可作为后续 PDF 生成或外部制版脚本的输入。

## 参考资料

- 《平版印刷拼版手册》（北京盛通彩色印刷有限公司工艺部，2007）：16P 垂直三折、16P 套 16P 外/内帖、横 16 开风琴折等页位图与余量公式。
- [小册子拼版指南：骑马钉、帖与爬移（Imposer Pro 中文）](https://www.imposerpro.com/zh/booklet-imposition-guide/)
- [Booklet Imposition Guide: Saddle-Stitch, Signatures & Creep](https://www.imposerpro.com/booklet-imposition-guide/)
- [Imposition Math: How to Calculate Page Order, Signatures & Creep (PDFPress)](https://pdfpress.app/blog/imposition-math-page-order)
- [Booklet Creep Compensation: The Math Behind Perfect Spine Alignment (PDFPress)](https://pdfpress.app/blog/booklet-creep-compensation-guide)
- [16-Page Prepress Layout: Signatures, Folding & Page Placement (PDFPress)](https://pdfpress.app/blog/16-page-prepress-layout)
- [调整 InDesign 中小册子的页面移位（Adobe）](https://helpx.adobe.com/cn/indesign/desktop/print/print-booklets/adjust-creep-settings-in-booklets.html)
