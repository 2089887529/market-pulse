# Market Pulse · 市场温度台

首页以沪深300、中证500和中证1000展示 A 股代表宽基的近十年 PE 分位、温度及数据日，并展示纳斯达克综合指数、标普 500 和 PeARL 珍珠币的价格与走势。估值表支持搜索、分类筛选和点击任一表头排序。再次点击同一列切换升降序，缺失值及不可比较的温度排在末尾。

## 数据与口径

| 资产 | 数据来源 | 展示指标 | 服务器采集间隔 |
| --- | --- | --- | --- |
| 纳斯达克综合指数 `^IXIC`、标普 500 `^GSPC` | Yahoo Finance 公开日线 | 最新日线点位、较前收盘涨跌、最近 252 个交易日的价格分位 | 15 分钟 |
| Pearl Research 主网珍珠币 | Kraken 现货 `PEARL/USD` 日线 | 美元价、较前一 UTC 日收盘涨跌、最近最多 90 个 UTC 日的价格分位 | 5 分钟 |
| 中港指数 | 百分位公开指数估值表 | PE、PE/PB/PS 近十年分位、原站 PE 温度与数据日 | 3 小时 |
| 美股指数估值 | 雪球基金指数估值表 | 标普 500、纳斯达克 100 的 PE、PE/PB 历史分位、PE 温度与数据日 | 6 小时 |

价格分位 = 样本中价格小于或等于当前价的天数 ÷ 有效样本天数 × 100%。最新日线可能尚在交易，休市时显示最近一个交易日。折线取最近最多 30 个样本，每张卡注明实际分位样本数。中港估值沿用百分位的口径及标签，每行保留详情链接。数据由上游按各自交易日历发布，显示采集时间和数据日期。

美股 PE/PB 分位采用雪球基金的历史样本口径。美股 PE 温度按 PE 分位的 10%、30%、70%、90% 划分为极冷、偏冷、正常、偏热、极热，达到分界点即进入较高一档。该源缺少 PS 分位，显示为“—”。估值行的 NDX 是纳斯达克 100；首页 IXIC 是纳斯达克综合指数，尚缺可核实的指数估值序列。[雪球基金指数估值](https://danjuanfunds.com/dj-valuation-table)

[百分位指数表](https://baifenwei.com/indices/) · [纳斯达克综合指数](https://finance.yahoo.com/quote/%5EIXIC/) · [标普 500](https://finance.yahoo.com/quote/%5EGSPC/) · [Pearl 项目](https://pearlresearch.ai/) · [Kraken 交易对](https://pro.kraken.com/app/trade/pearl-usd)

## 本地运行

需要 Python 3.10 或更高版本，仅使用标准库，无需 API 密钥。进入项目目录后运行：

```sh
python3 app.py
```

浏览器打开 `http://127.0.0.1:8176/`。浏览器每分钟获取服务器快照；“刷新数据”立即读取该快照。首次启动后服务器并发采集，各来源独立更新。采集失败会自动重试，已经成功采集过的数据会保留并标为缓存。首次失败且没有缓存时显示暂不可用。

页面顶部会提示具体采集失败的来源、有无缓存以及缓存时间。浏览器读取行情接口失败时保留已显示的数据，并在下次刷新时重试。恢复后提示自动消失。

## Linux 常驻部署

将项目克隆到 `~/projects/market-pulse`。在该目录执行：

```sh
install -d ~/.config/systemd/user
install -m 644 deploy/market-pulse.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now market-pulse.service
```

默认绑定回环地址。需要局域网访问时，将 `MARKET_HOST=你的服务器局域网IPv4地址` 写入 `~/.config/market-pulse.env`，然后运行 `systemctl --user restart market-pulse`。同一文件也支持 `MARKET_PORT` 和 `MARKET_STATE`。服务账户开启 linger 后可在开机后自动运行。用 `loginctl show-user "$USER" -p Linger` 查看，按需使用 `loginctl enable-linger "$USER"` 开启。

```sh
systemctl --user status market-pulse
journalctl --user -u market-pulse -n 30
ss -lnt 'sport = :8176'
```

访问首页及 `GET /api/market` 检查行情。接口按 `nasdaq`、`sp500`、`pearl`、`valuations`、`usValuations` 返回 `status`、最后成功采集时间 `fetched` 和 `data`。有效状态为 `ok`、`cached`、`unavailable`，首次采集期间个别来源可能尚未出现。缓存默认位于 `~/.local/state/market-pulse`。

## 维护

- `feeds.py` 负责上游读取和分位计算，`app.py` 负责采集、缓存和 HTTP 服务。
- `static/` 是浏览器界面，`deploy/` 包含 systemd 用户服务模板。
- 更新前记录 `git rev-parse HEAD`，更新后重启本服务。需要回退时检出原提交并重启。停用本服务使用 `systemctl --user disable --now market-pulse`。
