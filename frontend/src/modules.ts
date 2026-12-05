import {
  Activity, Box, FileText, Fingerprint, Layers, MapPin,
} from "lucide-react";

export const modules = [
  {
    path: "/sequence",
    title: "蛋白质序列分析",
    summary: "氨基酸组成与理化性质",
    description: "查看氨基酸组成、分子量、等电点等序列统计。",
    icon: Fingerprint,
    color: "cyan",
  },
  {
    path: "/annotation",
    title: "蛋白质功能注释",
    summary: "蛋白质家族、结构域与 GO",
    description: "沿序列查看结构域、功能位点和 GO 注释，以及每项结果引用的来源。",
    icon: Layers,
    color: "blue",
  },
  {
    path: "/structure",
    title: "三维结构预测与可视化",
    summary: "结构查询、预测与可信度",
    description: "在同一页面查询、预测或上传结构，交互查看模型、残基和可用的可信度数据。",
    icon: Box,
    color: "mint",
  },
  {
    path: "/report",
    title: "综合分析报告",
    summary: "汇总结果与导出文件",
    description: "汇总当前任务已完成的结果，并按需要导出报告或分析文件。",
    icon: FileText,
    color: "blue",
  },
  {
    path: "/secondary-structure",
    title: "蛋白质二级结构预测",
    summary: "螺旋、折叠与卷曲轨道",
    description: "查看基于序列的二级结构预测，或从已有三维坐标提取二级结构。",
    icon: Activity,
    color: "cyan",
  },
  {
    path: "/localization",
    title: "蛋白质亚细胞定位预测",
    summary: "定位预测与数据库证据",
    description: "查看适用模型的定位预测和已知数据库注释，并核对物种范围与数据来源。",
    icon: MapPin,
    color: "mint",
  },
] as const;

export type AnalysisModule = (typeof modules)[number];
