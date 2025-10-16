# 章节-模块映射（首批模板）

## 响应书（DOCX）
- 封面（Cover）→ `project.title`、`company.name`、`meta.watermark`、`meta.date`。
- 目录（TOC）→ 自动生成，使用 Heading1/2/3。
- 公司简介（About）→ `company.profile`、`company.scale`、`company.honors[]`。
- 公司资质（Certificates）→ `company.licenses[]`、`company.certifications[]`（可附图）。
- 案例与业绩（Cases）→ `company.cases[]`（行业、金额、周期、联系人）。
- 需求理解（Understanding）→ `solution.context`、`solution.objectives`、`risks[]`。
- 技术方案（Solution）→ `solution.architecture`、`solution.diagram`、`solution.components[]`。
- 实施计划（Plan）→ `solution.milestones[]`（里程碑、起止、责任人）。
- 服务与SLA（SLA）→ `solution.sla[]`（指标、阈值、响应/修复时间）。
- 安全与合规（Security）→ `solution.security`、`compliance.checklist[]`。
- 商务与条款（Commercial）→ `commercial.summary`、`commercial.terms[]`、`deviations[]`。
- 团队与履约（Team）→ `team.org`、`team.members[]`（含简历片段）。
- 结尾与承诺（Commitment）→ `commitment.text`、`legal.signature`。

## 幻灯片（PPTX）
- 标题页（Title）→ `project.title`、`company.name`、`meta.date`。
- 目录页（Agenda）→ 5 点以内；可自动生成。
- 公司概览（Company）→ `company.profile`、`numbers[]`、`advantages[]`。
- 方案综述（Overview）→ `solution.summary`、`diagram`、`value[]`。
- 实施与保障（Delivery）→ `milestones[]`、`team`、`sla[]`。
- 结尾页（Closing）→ `contact`、`qna`。

## 变量映射与来源
- 来自爬虫抽取：`project.*`、`deadline`、`buyer`、`scores[]`（见 `../crawler/extraction.md`）。
- 来自知识库/固定资产：`company.*`、`licenses[]`、`cases[]`（由后台维护）。
- 来自AI生成/编辑：`solution.*`、`risks[]`、`value[]`（见 `../ai/prompts.md`）。

## 表格批量渲染
- 简历列表：`{{#team.members}}姓名：{{name}}｜证书：{{certs}}｜项目：{{caseTop1}}{{/team.members}}`。
- 里程碑：`{{#solution.milestones}}第{{no}}阶段：{{name}}（{{start}}–{{end}}）{{/solution.milestones}}`。

## 必填/可选校验
- 必填：`project.title`、`company.name`、`solution.summary`、`team.members[>=3]`。
- 可选：`deviations[]`、`cases[]`、`diagram`（缺失时以“文本+占位图”替代）。
