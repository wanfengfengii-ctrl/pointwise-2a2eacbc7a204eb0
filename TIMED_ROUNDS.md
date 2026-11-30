# 弹性试排的办理约定

请求沿用 README 的 JSON、编号和错误格式。成功办理返回 200。

## 开办与查轮

`POST /timed-rounds` 接收 `scene`、`round`、`version`、`anchors` 和 `elastic`。`version` 是该场所绑定稿件的一个正式稿次。`anchors` 列出至少一个接入句的正式稿句位。`elastic` 的键是可调空拍所属的正式稿句位，以十进制字符串表示。值为 `[下限, 上限]`，两端均为 1–4 的整数，区间含两端并须包含该句原稿空拍。原稿空值按零拍解释。场已闭、该轮已开试排或该轮已有实领单时，开办返回 409。之后发布的新稿不改变该试排轮的正式稿次。

`POST /timed-rounds` 的成功响应与 `GET /timed-rounds/{scene}/{round}` 使用同一种查轮结果。`scene`、`round`、`version` 标明本轮出处，`policy` 说明服务统一采用的确定补偿口径，`rows` 采用原全稿拍表的行字段，列出按稿序的实际计划 `start_beat` 和 `pause_beats`。`pauses` 列出各句当前有效的试排回批原执。`fixed_starts` 列出各固定句位的 `position`、`start_beat`、`anchor` 和 `sheet_no`。`anchor` 为布尔值，标明该句是否为预定接入句，`sheet_no` 为该角色首单号，尚无该出处时为 `null`。同一句同时来自接入点和已发单时可查到两项出处。未知试排轮返回 404。

## 申请停顿与领单

`POST /timed-rounds/{scene}/{round}/pauses` 接收 `sheet_no`、`position`、`request_id` 和 `pause_beats`。`position` 是热身原单内的句位，`pause_beats` 为 1–4 的整数。原单须来自同场同稿次的较早普通轮。可调空拍只按开办时登记的范围调整，回批只能申请替换非可调句后的停顿。未被回批替换且未登记为可调的停顿沿用原稿。首句仍从第 0 拍开始，全稿按句长与句后空拍保持连续的拍序。

成功原执包含 `scene`、`round`、`version`、`request_id`、`pause_beats` 和 `source`。`source` 沿用原单出处字段，含 `sheet_no`、`sheet_position` 和 `release_position`。同一正式句位的新成功回批替换该轮当前采用的值，早先成功原执仍可复领。试排回批请求号在试排回批中唯一。同号同参返回原执，同号异参返回 409。串场、稿次不符、来源轮次不符、申请修改可调位或无法兑现申请时返回 409。未知原单返回 404，原单句位越界和非法输入返回 400。无解时查轮结果保持。

角色沿 `POST /sheets` 领单，沿 `GET /sheets/{sheet_no}` 读原单。首次发给该角色的练读单固定其所列各句的绝对起拍，后续回批与新发单继续兑现这些起拍。原单记下签发时的计划空拍。后续调整可合法改变本轮计划空拍，原单仍按签发时的内容复领。闭场后可查轮、读原单或凭原请求等参复领，首次开办、试排回批和试排发单返回 409。普通回批及按实领单核对普通回批的场册沿用原接口，普通回批的停顿不进入试排拍表。

## 四句样例

`tests.timed_round_fixture.seed_room` 在空测试库建立 `room` 场的正式稿和第 1 轮热身单。A、X、E、Z 依次读，各长 1 拍，原空拍分别为 `null`、2、2、`null`，原起拍为 0、1、4、7。`lead` 读 A、X，`echo` 读 E，`cue` 读 Z。运行 `python3 -B -m tests.timed_round_fixture` 可观察普通回批分别加一拍、两拍后常规领单的结果。

在同一份初始样例的空库中，开办试排轮的请求为 `{"scene":"room","round":2,"version":1,"anchors":[4],"elastic":{"2":[1,3],"3":[1,3]}}`。向 `/timed-rounds/room/2/pauses` 报 `{"sheet_no":1,"position":1,"request_id":"pause-one","pause_beats":1}`，再为 `echo` 和 `cue` 发单。Z 在第 7 拍，E 可随口径在第 4 或第 5 拍。用新回批号把 A 改停两拍时，已交 E=4 则返回 409 并保持原表。已交 E=5 则须受理，新领单仍兑现 E=5 和 Z=7。申请改停四拍两种情况下均无解。重新打开同一数据库后，已成功回批和旧单仍可用原请求复领。

也可按 A、E、X、Z 的稿序另开一场。角色和各句原停顿保持，固定第 4 句起拍且仅让第 2 句后的空拍在 1–3 间可调。先交 E 的第 1 拍角色单，再凭热身单中 X 的单内句位把 X 停顿改成 3 拍。申请可办，当前 E 后空拍变为 1，E 与 Z 起拍仍为 1 和 7，原 E 单保留签发时的 2 拍计划空拍。

## 运行清单

`.pointwise-runtime.json` 的 `version` 为 1，`kind` 为 `api`。`setup` 是准备命令的 argv 列表，空列表表示可以直接运行。`start`、`verify` 和 `demo` 分别使用一个 argv。启动时由运行方替换 `${POINTWISE_HOST}` 和 `${POINTWISE_PORT}`，服务仅监听 `127.0.0.1`。`readiness_path` 读取样例现版。`verify` 跑完整原回归，`demo` 展示原有的发单、回批与闭场。
