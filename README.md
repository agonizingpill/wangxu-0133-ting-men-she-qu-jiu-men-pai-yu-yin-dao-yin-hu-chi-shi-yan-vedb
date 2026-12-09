# 听门 · 社区旧门牌语音导引互斥实验

虚构的沙蒲社区门牌口述馆只有两个展台。志愿者先向居民借读旧门牌，再播放一段找门的口述。方向词由邻居分批校对。团队担心两份引导打扰同一家、样本少的报错造成误熔断、公开旧门牌数量不一致。听门接收展台播放日志和试验协议，交付可撤回的匿名分流。

查询围绕旧门牌语音站的家庭触达，交付可复核的匿名语音卡分流决定及熔断后基线。两个导引试验争用同一设备时每个家庭只占一格，短窗播放故障导致对已入组者也回退。

## 启动和复盘

需要 Python 3.11.2。以下命令在仓库根目录运行。

```sh
python3 -m app seed
python3 -m app demo
python3 -m app call eligible-household --role viewer --body '{"code":"H-381","at":500}'
python3 -m unittest
docker compose up -d --build --wait
curl http://127.0.0.1:19812/health
```

服务 HTTP 的 `POST /session` 接受 `role` 和 `password` 并发放短期令牌。以 `Authorization: Bearer` 提交到 `POST /commands/<命令>`。`GET /commands` 列出当前权限范围。演示账号为 `admin`、`operator`、`viewer`，默认密码分别为 `admin-demo`、`operator-demo`、`viewer-demo`。

## 业务命令

| 模块 | 命令 | 用途 |
|---|---|---|
| 匿名家庭槽位 | `eligible-household` | 当班登记家庭匿名码，同日跨设备只保一个有效槽位。 |
| 旧址音卡 | `resolve-direction-clip` | 兜底语音必须有校听字幕且匹配街块和速度需求。 |
| 试验排他层 | `preview-experiment-layer` | 按时间和优先级为入口排他层选唯一获胜试验，并按匿名码稳定分桶。 |
| 语音播放计数窗 | `check-playback-fuse` | 按滚动窗口统计最多一次同设备上报，Wilson 下界越阈触发熔断。 |
| 查看分流收据 | `choose-direction-guide` | 将最早分桶写入收据，随播放熔断和家庭授权实时兜底。 |

在线算法采用定盐散列分层、互斥层占位和 Wilson 下界熔断。有效记录、修订证据和操作回执经 SQLite WAL 持久化；命令执行和审计提交在同一事务。接口可用相应 `get-*`、`browse-*` 和 `revisions-*` 命令复核旧值与修订来源。

`fixtures/day.json` 包含虚构业务样例、操作和预期响应。第二次运行 `seed` 保留在线修订。`demo` 使用独立临时数据库并逐步输出 JSON。

容器包含 API、HTTP 网关、后台检查、SQLite 一致性备份与审计处理。默认数据库为 `data/service.sqlite3`。本地操作与容器的配置方法见 [运行手册](docs/operating.md)。项目采用 [MIT License](LICENSE)。
