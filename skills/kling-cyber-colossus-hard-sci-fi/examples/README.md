# 创作方向与本地测试示例

- `peng-city-shadow-50s.json`：原创《阴影共同体》，机械鲲鹏/城市阴影，五镜分别为9、6、12、13、10秒，共50秒。3025年与518/322/78米等均为可编辑虚构示例。
- `orbital-megastructure-50s.json`：原创《晨线检修》，2150年开口环形轨道船坞、外径1200米、六条径向桁架，独立世界观；不沿用鲲鹏结构，真空外景无空气雾/传播轰鸣。
- `user-colossus-template.json`：用户巨物优先；240米重载舰为待替换占位，未确认，不代表用户事实。
- `single-shot-revision.patch.json`：只修改S03主动作与节拍，不改其他镜头或结构/QC。
- `offline-test-results.json`：2.0.0 历史禁网mock测试摘要和94条用例结果，81次真实CLI调用。路径/ID/证据完整性测试不是模型画面效果测试。

所有三份项目：无真实参考图、无生成任务、无媒体文件，5镜QC均为`not_run`；事实卡均待确认。`validate`通过只表示计划自洽，参考占位仍会报警，不能据此上传或标为视频通过。

从技能目录运行：

```bash
python3 workflows/storyboard.py validate examples/peng-city-shadow-50s.json
python3 workflows/storyboard.py export examples/peng-city-shadow-50s.json --output examples/review-v1
python3 workflows/storyboard.py impact examples/peng-city-shadow-50s.json --shot S03 --patch examples/single-shot-revision.patch.json --output examples/impact-v1.json
python3 workflows/storyboard.py revision examples/peng-city-shadow-50s.json --shot S03 --patch examples/single-shot-revision.patch.json --reason '精炼主动作' --output examples/peng-city-shadow-50s.v2.json
```

输出必须是新路径，重复运行同一输出会拒绝，不覆盖原文件。示例中未执行账号检查、上传、真实图片/视频/TTS、媒体播放QC或剪辑。只有用户明确制作并完成执行层逐付费项预览确认后，才可能进入生成。

2.1 使用[双图工作流](../references/dual-reference.md)。三份分镜均预设双图职责。用户模板未替换时拒绝执行。双图验收结果见 dual-offline-results.json，使用临时纯色测试图和模拟状态，无真实付费或画面验收。
