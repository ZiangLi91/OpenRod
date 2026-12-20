# 从铺层到方案选择

每次计算使用一份 JSON。示例提供 [路亚](../examples/design/lure.json) 和 [台钓等效管](../examples/design/fixed.json)。在项目根目录执行，输出目录需要是新路径。

```sh
python -m pip install -e .
python -m openrod.search examples/design/lure.json results/study/lure
python -m openrod.search examples/design/fixed.json results/study/fixed
python examples/design/studio.py results/study
python examples/design/refine.py results/study
```

打开 results/study/OpenRod.html。这个离线查看器针对上述两组示例，锁定任意参数可进一步缩小范围。表格显示的是预计算组合。导出选中方案后用 `python -m openrod.search OpenRod-lure-41.json results/recheck` 重算。自定义变量集请直接使用命令行。追加 `--skip-cast` 可只做选型和制造展开。

## 输入与目标

- case.design 定义直线锥度、芯模、每层材料、覆盖范围、角度、搭接和配件位置，参见[裁切规则](manufacturing.md)。catalog 中的弹性常数、密度和配件质量为示例假设。Demo 是虚拟材料，借用了示例布的几何和面密度。不能凭该代号采购。实测数据要记录来源和批次。
- variables 中路径按零起始编号，例如 design.plies.2.span_mm.1 为第三层终点。列出允许的值即可。未列出的参数保持原值。连续范围先离散成列表。留空对象表示只算基准设计。
- limits 以闭区间约束质量、从竿底量起的重心、一阶频率、线性柔度、绕给定参考点的挥动惯量和水平静力矩。minimize 指定其中一个指标。按目标值升序，用未舍入值排序，完全相同时优先高频，再按原始编号升序。仅在组合内选择，保留被拒绝方案与原因。无解时不生成 selected。
- 基准算例只含竿管和表列配件。台钓为 4.5 m 连续等效管，没有节间搭接和配件。路亚用 1.98 m 竿和简化旋转线杯动力学测试，沿用纺车竿示例导环，不能用来标定真实纺车轮。balance_pivot_mm 只定义惯量和静力矩的参考点。静弯、模态与挥动均在粗端约束。
- motion 定义等效坠或饵质量、竖直静止初态垂线、手柄转角和动作时间、线刚度、线杯等效质量与阻尼、释放时间和积分设置。仅对基准和入选设计跑非线性抛投。峰速和峰张力未参与筛选。可选 `line_EA_N`（鱼线拉伸刚度 EA，N）让线刚度按 EA ÷ 当前自由线长随放线变软，此时 `line_N_m` 不再使用。
- 目标为演示设定。路亚要求一阶频率 5–10 Hz、柔度 320–380 mm/N。台钓要求 2.3–5 Hz、1050–1255 mm/N。两组均求最低质量。参见[加密复算](../benchmarks/reference/design-refinement.csv)。原始和加密网格各枚举一次，时间步减半只复核原方案的动态指标。

## 计算与边界

单层采用平面应力、工程剪应变。先由材料坐标柔度求刚度 Q，再用应变变换矩阵 T 计算 Q̄ = TᵀQT。以壁厚中面为原点，沿径向向外积分 Q̄、zQ̄、z²Q̄ 得 A、B、D。基础推导见 [Nettles, NASA RP-1351](https://ntrs.nasa.gov/citations/19950009349)。

梁参数使用另行定义的同心环近似。每层以实际环面积或截面二次矩加权叠加 Q̄，对总矩阵求逆，取相应柔度对角元的倒数估算刚度。剪切乘可配修正系数，扭转取二倍直径二次矩权重。该简化保留径向顺序对弯曲的影响。完整 ABD 仅供分析，未直接求解壳体翘曲、弯扭耦合和局部失效。GJ 只导出，不进入平面求解。搭接只计均布附加质量。接缝方位不改变当前力学结果。预浸料裁片质量与固化管质量采用独立的面密度和体密度输入。

在层端及配件处插入节点，导环、轮座作为平动点质量。导环参与线力路径。固定铺层区内线密度沿直线锥管线性变化，精确积分平动一致质量，转动惯量和刚度用中点值。假设不计附件偏心、局部加刚、握把、渔轮本体、气阻及水面。实验验证前不据此推断安全载荷、强度和真实抛距。

## 文件

每个案例的 candidates.csv 是筛选记录，search.json 保存全部输入与响应。base 和 selected 中有制造清单及 SVG、截面参数 sections.csv、逐单元 A/B/D 数组 laminate.npz、单位力线性响应 compliance.csv、指标 metrics.json、抛投历程 cast.csv 和节点状态 states.npz。线性柔度用于比较小载荷响应，不能直接线性外推到大挠度。
