# 从芯模到裁片和装配表

本模块用于评审单节设计。示例为合成的 1.98 m 纺车轮路亚竿和 900 mm 台钓竿节。每个 JSON 描述一根直线锥度芯模。多节竿应逐节建立文件，另行验证插接长度、节间配合与载荷传递。

在项目根目录安装后运行

```sh
python -m openrod.manufacturing examples/manufacturing/spinning.json results/spinning
python -m openrod.manufacturing examples/manufacturing/pole-section.json results/pole
python -m unittest discover -s tests
```

## 设计输入

- 在与设计文件同目录的 catalog.json 维护材料和配件。每层可引用不同材料。示例供应商 [Easy Composites](https://www.easycomposites.co.uk/xc130-150g-unidirectional-prepreg-carbon-fibre) 的 XPREG XC130 150 g/m² UD，幅宽 300 mm，标称压实厚度 0.15 mm，树脂质量占比 37%。型号字段省略包装长度后缀。采购时核实实际卷长、批号、纤维面密度口径、储存记录和工艺适用性。未推断原丝牌号。
- [Fuji 配件目录](https://anglersresource.net/wp-content/uploads/2021/04/ANGLERS-RESOURCE-2020-CATALOG-low-res.pdf) 用于查系列与规格。目录年份为 2020，现货及具体套管规格待核实。环号与轮座型号为候选值，位置为演示设计。参考[静载校环方法](https://anglersresource.net/our-resources/static-load-tutorial/)复核。
- 坐标 x 从本节粗端向梢端递增，单位 mm。plies 按从芯模到外表面的顺序执行，每行单独裁一片、绕一圈，span_mm 指起止坐标，lap_mm 是单圈总搭接余量，seam_deg 为相对定位基准的接缝方位。沿粗端向梢端看，周向正角取顺时针。angle_deg 是在展开面中央母线处从粗到细朝正周向旋转的纤维角。卷料纤维沿图中水平向右，正周向在未旋转时朝上。斜裁禁止翻面代替反向铺层。
- parts 以轮座中心、导环中心、顶环的名义安装站位为准。质量缺失时留空，不能当作零质量。角度、接缝、裁片数量和位置均为假设，不代表供应商的成竿配方。

## 结果与算法

| 文件 | 内容 |
|---|---|
| layup.csv | 顺序、铺层作用、供应商、型号、角度、接缝、两端弧长、裁片面积、质量和排料坐标 |
| roll-N.svg | 每种材料一张毫米单位展开图。outline 为轮廓，notes 为非裁切标注。坐标从卷料左下角算起 |
| bom.csv | 卷长和配件数量，附来源。用量不含试片、端部修边、报废和包装取整 |
| assembly.csv | 逐件安装站位、名义竿径、轮座径向间隙与待核事项 |
| profile.csv | 层端和配件分段的铺层编号、名义壁厚与中点外径。可供划分梁网格 |
| design.json、catalog.json | 保存本次输入。每个版本使用独立的输出目录 |

轴向长度为 L，芯模直径加上内层厚度的两倍及本层厚度，得到中面端径 D₀ 和 D₁。母线长为 s = hypot(L, (D₀−D₁)/2)。两端弧长分别为 πD + 搭接量。净面积按 s 乘两端弧长均值计算。估算预浸料质量等于面积乘纤维面密度再除以 (1−树脂质量分数)，不含离型纸。切勿把预浸料总克重当作纤维克重重复计算。

圆台按扇环离散，直管按矩形处理。搭接按切向近似增加。固定纤维方向，按包围盒长度降序并排放置，不保证最优。遇到超幅、跨越下层台阶、轮座中心孔径不足时拒绝生成。接缝局部增厚、压实偏差、导环绑线、涂层、胶层与衬套未计入。轮座仍须检查全长及装入路径。

## 生产前须复核

SVG 为评审草图，未经机台标定。材料批次、固化制度、铺贴可行性、裁刀补偿、试卷实厚、梢径与配件配合均需实测。单向料角度仅在参考母线定义，锥面沿周向会有偏差。当前求解器没有自动把铺层转换成 EI、GA 或强度，也没有把配件自动加入质量矩阵。后续应用实测单层正交性能、铺层理论、整节静弯和模态试验建立映射。勿依据示例直接量产或标注负载上限。
