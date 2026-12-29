# OpenRod

[English](README.md) · [模型与假设](docs/model.zh-CN.md) · [收敛性数据](benchmarks/reference/convergence.csv)

研究路亚竿与台钓竿在挥动时怎样弯曲，以及鱼线张力如何影响竿形和饵坠运动。两个算例都使用合成参数，尚未通过实竿实验验证。

[![OpenRod 67 低可视度涂装、金色座舱盖与尾喷管锁头](examples/appearance/openrod-67.jpg)](examples/appearance/README.zh-CN.md)

**OpenRod 67** 是「04 外观搭配」的默认展示竿。拖动旋转查看涂装，点「开始搭配」进入衣橱。展示模型只用于观察外观，不参与力学计算。

## 快速上手

Mac 上下载并解压源码后，可以双击 **启动 OpenRod.command**。也可在 Python 3.10+ 的虚拟环境中，从项目目录手动启动：

```sh
python -m pip install -e .
python examples/design/workbench.py
```

打开终端显示的本机地址。先用路亚模板把芯模根径从 10 改到 10.5 mm，点「计算竿体」，看看质量和弯曲以什么方向变化。不能只打开 HTML 运行完整版；计算由本机 Python 完成。

## 工作台有什么

| 页面 | 能做什么 |
| --- | --- |
| 01 竿体设计 | 改芯模、铺层、导环和轮座，算质量、重心、频率和弯曲；裸胚与成品对比；竿尖挂重的大变形弯曲试验。 |
| 02 找方案 | **筛选**：按目标在候选铺层和尺寸里找方案。**按手感反推**：在图上拖动目标点，或输入「挂多重、举多少度、下垂多少」，程序反推芯模锥度和铺层长度；举竿角度 0–90°、挂重都能用滑块调；显示快慢调（调性，如 7:3）并能把调性设成目标；「播放」按钮把挂重从 0 加到估算断裂再退回，或把竿从 0° 举到 90°（扛不住就停在断裂角度）。**抛投模拟**：看饵速、线张力和抛投回放。 |
| 03 导出文件 | 保存设计 JSON；下载制造草稿 ZIP（裁片 SVG、铺层表、物料清单、配件表）。裁片按真实外形省料排版，可设一次排几支，量产时比旧的包围框排法省约 16–27% 卷长。 |
| 04 外观搭配 | 换装式挑竿身文字、手把、轮座、轮帽、导环和配色，3D 预览，可上传自制零件模型和竿标。只管好不好看，不影响计算。 |

详细用法见[工作台指南](docs/workbench.zh-CN.md)和[外观搭配说明](examples/appearance/README.zh-CN.md)。断裂按最大纤维应变（默认 1%，可改）估算，调性按弯曲转角累计到一半的位置计算，都只适合比较方案，不是实测值。模型规格见 [SPEC](docs/SPEC.zh-CN.md)。

## 命令行参考算例

| 算例 | 竿长 | 饵坠质量 | 线长与释放条件 |
| --- | --- | --- | --- |
| lure | 2.1 m | 12 g | 初始垂线 0.55 m，0.18 s 解锁旋转线杯 |
| fixed | 4.5 m | 3 g | 定长线 3.7 m，单个等效坠 |

## 运行

在 Python 3.10 或更高版本的虚拟环境中，从项目根目录执行以下命令。

```sh
python -m pip install -e .
mkdir -p results
cd results
python ../tests/verify.py > verification.txt
OPENBLAS_NUM_THREADS=1 python ../benchmarks/run.py
python ../benchmarks/report.py
```

打开 results/validation.html 查看动态竿形、饵坠轨迹和张力。验证程序失败时会报错退出。收敛测试覆盖 16、32、64、128 单元，采用 0.5、0.25、0.125 毫秒三个步长，具体组合见数据表。

## 如何解读结果

29 项检查覆盖质量矩阵、刚体转动、纯弯曲、刚度导数、模态频率、导环受力、松弛与能量收支等。另有可选开关：鱼线刚度随放线长度变化、导环高度、渔轮出线口位置和竿身材料阻尼，默认关闭。路亚与台钓算例没有实测材料、空气阻力、真实线组和入水模型。示例中的末态横坐标不能作为抛距。

独立的飞钓参考算例采用已修正的质量矩阵，线速仍与论文有差异。后续实验应分开记录参数标定与独立验证工况。提交修改请参考[贡献说明](CONTRIBUTING.md)。许可证为 [Apache 2.0](LICENSE)。

## 制造设计

[裁片、铺层与配件说明](docs/manufacturing.md) · [路亚竿设计](examples/manufacturing/spinning.json) · [台钓竿节](examples/manufacturing/pole-section.json)

运行 `python -m openrod.manufacturing examples/manufacturing/spinning.json results/spinning` 生成排料图、逐层裁切表、物料清单、装配位置和竿身截面表。设计文件里加 `"copies": 5` 可一次排 5 支。示例仅供设计评审。

## 参数化设计与逆向筛选

[设计工作流](docs/design.md)将材料、铺层、导环和轮座接到求解器。运行 `python -m openrod.search examples/design/lure.json results/trial` 可同时生成设计筛选结果、基准及入选方案的制造文件和抛投记录。运行 `python -m unittest discover -s tests` 检查材料、设计和制造模块。完整实物验证仍待开展。
