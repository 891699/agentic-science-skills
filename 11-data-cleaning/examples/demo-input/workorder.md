# 清洗工单（示例）

- 主键：sample_id + metric + date
- 哨兵值：-999、9999（视为缺失，不需要填补）
- 不得插补缺失或无效值
- 单位换算：NO2 -> ppb，PM2.5/SO2 -> µg/m3
- 允许范围见 rules.json
