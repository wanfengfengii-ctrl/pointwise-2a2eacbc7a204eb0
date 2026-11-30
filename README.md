# 榆桥社区朗读排练室

活动组提供分句读稿、分段和角色表。编排员从定稿开草稿，按序修改后发布。领读员查询角色拍表，并为每轮发固定练读单。教练用现场原单回批，后续练读单用有效提示更新起拍。值班员闭场时按实际发单和成功原执冻结场册，供下一班核对。

## 运行与验收

仅使用 Python 3.11 标准库和 SQLite。从项目根目录运行，数据库路径的父目录须已存在。

```sh
python3 -B -m app.rehearsal.http --db rehearsal.sqlite3 --sample
```

默认地址为 `127.0.0.1:8000`。可用 `--port` 指定端口，用可重复的 `--scene SCENE MANUSCRIPT` 登记本地场次。`--sample` 补齐 `river` 稿件和 `morning` 场次，可重复启动。已修订样例、手工稿、现场单、原执和场册保持。已登记场次不能改绑稿件。

控制台物化时提供标准回归入口 `python3 -B check_project.py`。直接运行完整套件及样例演示的命令如下。

```sh
python3 -B -m unittest discover
python3 -B -m tests.test_http --demo
```

演示使用临时目录和环回端口，会实际查询拍表、发单、受理回批、核对更新后的起拍、闭场和重开复领。确定性验收场景见 `docs/regression.md`。

## JSON HTTP 接口

`POST` 使用 UTF-8 `application/json`，请求体上限为 1 MiB。成功返回 HTTP 200。错误对象包含 `error` 和 `message`。稿件、场次、请求号使用 1–64 位 ASCII 标识，首字符为字母或数字，其余允许字母、数字、点、连字符及下划线。角色、段名、读句与批注使用非空文本。编号、句位和轮次从 1 起，起拍从 0 起。

| 接口 | 输入 | 成功结果 |
| --- | --- | --- |
| `POST /drafts` | `manuscript`、`base_version`、可选 `roles`。首稿基准为 `null` 且须指定角色表 | 工作草稿、当前候选行和 `draft_id` |
| `GET /drafts/{draft_id}` | 草稿号 | 工作草稿。发布后保留基准和发布版号，候选行及角色表清空 |
| `POST /drafts/{draft_id}/actions` | `actions` 有序数组 | 应用整批动作后的工作草稿 |
| `POST /drafts/{draft_id}/publish` | `{}` | 冻结的正式版、角色表、段界和逐句标注 |
| `GET /manuscripts/{id}/releases/current` 或 `GET /manuscripts/{id}/releases/{version}` | 稿件及所需稿次 | 当前或指定正式版 |
| `GET /manuscripts/{id}/schedule?role=lead&version=1` | `role`、可选 `version`，省略时读当前版 | 基于编排停顿的角色拍表、段界和正式版号 |
| `POST /sheets` | `scene`、`round`、`role`、`request_id` | 固定练读单和实际发单号 `sheet_no` |
| `POST /feedback` | `sheet_no`、原单内 `position`、`comment`、`request_id`、可选 `pause_beats` | 受理号、原单出处、批注及首执 |
| `GET /sheets/{sheet_no}` | 单号 | 原练读单，含冻结拍表、正文和提示 |
| `GET /sheets/{sheet_no}/feedback` | 单号 | 本单已受理的回批历史，按受理顺序排列 |
| `GET /feedback/{feedback_no}` | 受理号 | 原批注、出处和首执 |
| `POST /closeouts` | `scene`、`request_id` | 唯一冻结场册与 `archive_no` |
| `GET /closeouts/{archive_no}` | 场册号 | 同一覆盖明细、成功首执、待办和首个闭场请求号 |
| `POST /timed-rounds` | `scene`、`round`、`version`、`anchors`、`elastic` | 开办弹性试排轮并返回查轮结果 |
| `GET /timed-rounds/{scene}/{round}` | 场次与轮次 | 试排轮补偿口径、全稿计划拍表、有效原执与固定起拍出处 |
| `POST /timed-rounds/{scene}/{round}/pauses` | `sheet_no`、`position`、`request_id`、`pause_beats` | 试排回批原执 |

弹性试排的开办、补偿口径、试排回批与领单约定见 `TIMED_ROUNDS.md`。

### 编排动作

一批动作在同一事务执行，句位按每步执行前的草稿解释。`move` 的 `to` 是移除源句后插入的位置，可为末尾之后一位。`copy` 的 `to` 在保留源句的候选列中解释。以下为各动作独立输入示例。

```json
[
  {"op":"move","from":1,"to":2},
  {"op":"copy","from":2,"to":3},
  {"op":"delete","position":1},
  {"op":"insert","at":1,"line":{"text":"请停","section":"opening","role":"lead","read_beats":2,"pause_beats":null}},
  {"op":"annotate","position":1,"changes":{"read_beats":3,"pause_beats":1}},
  {"op":"roles","roles":["lead","echo"]}
]
```

搬移保留原句。复制和补写各生成独立句，即使文字、标注和位置相同。`annotate` 可修改 `section`、`role`、`read_beats`、`pause_beats`。要换成新的读句，可删除后补写。发布核对角色分派、整数拍标注和连续段界。每个段名只占一个连续段。动作非法时撤回该批动作。空稿、非法拍长、分段或角色分派返回 400。过期基准和已发布草稿返回 409，当前稿次及历史正式稿仍可查。

### 起拍、发单与回批

首句第 0 拍开始。每句起拍加句长再加句后有效停顿，即为下一句起拍。句长是正整数拍，停顿是 `null` 或 1–4 整数拍。`null` 的计算增量为零。全稿跨段连续计拍，按角色选行后保留全稿中的 `position` 和 `start_beat`。角色练读单另外从 1 编 `sheet_position`。发单使用发单时本场已受理且原句仍在的批注，最后一次确认停顿覆盖编排值。空停顿的回批仍有提示与原执，拍表保留已有有效确认或编排值。

发单以场次、轮次、角色和请求号共同识别已办请求。相同组合即使在闭场后也返回已冻结的原单。没有正式稿、当前角色没有领读行或已闭场时，新发返回 409。未知场次、正式稿次或角色返回 404。角色单遗漏了全稿中的其他角色行，回批只接受原单实际拥有的 `sheet_position`。按原单位置解出的正式版及 `release_position` 会随首执固定。旧单原句删除后仍可提交并查回合法历史回批，新单该处没有旧句提示。回批请求号全局唯一，同号同参返回原受理，同号异参返回 409。省略 `pause_beats` 与显式填 `null` 等价。未知原单返回 404，原单句位超界或非法停顿返回 400。

### 闭场和历史

闭场以实领单号逐张核对成功原执。已有回批的单标记已回批，其他实领单形成待办。场册按单号和受理号稳定排序。闭场请求号全局唯一，同号异参返回 409。已闭场次用新闭场请求号仍复领唯一场册。闭场之后可继续提交符合原单合同的历史回批，冻结场册反映闭场事务当时的记录。原单、批注首执或场册未知时返回 404。
