# 本地示例：未运行、未生成、未视觉验收

- `old-house-plan.json`：老屋开门三镜，每镜五秒，总十五秒；纯文本路线、无强制参考素材；第三镜允许无手。
- `old-house-prompts.txt`：由本地 `prompt` 命令导出的结构化全镜提示词；不是生成回执。
- `human-qc-template.json`：必需人工填写的空表，所有结论均 pending，不能直接提交为合格 QC。

## 看与验证

从包目录执行：

```bash
python3 workflows/pov.py lint examples/old-house-plan.json
python3 workflows/pov.py prompt examples/old-house-plan.json --shot S02 --output "$OUT/S02-prompt.txt"
```

`OUT` 必须是事先明确选择的现有输出目录。同名文件不覆盖。

不要把 `old-house-plan.json` 的 planned 状态改成 passed。真实生成成功应记为 succeeded，写实际文件与 task_id（无远程任务则 null）；通过人工逐维度观看记录后，另外输出 QC，并显式把路径写入该镜 output.qc。

返修版默认只导出 failed 镜头提示词，邻镜保留但验证接缝；返修需新授权。装配必须全部真实通过，默认保留声音、不加配乐，只有 `--mute` 去音轨。

字段、人工证据和返修规则见 [schema](../references/pov-schema.md)。本例没有任何生成视频、合格人工记录或模型成果。
