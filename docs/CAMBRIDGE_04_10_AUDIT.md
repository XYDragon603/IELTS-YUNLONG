# Cambridge IELTS 4–10 全量导入审计

审计日期：2026-10-25

后续模板复核见 [全库题面与机考模板复核](EXAM_TEMPLATE_AUDIT_2026-10-25.md)：本文件的“可用”不代表机考题面已全部对齐。剑4–8仍为原卷图后作答，剑9–11尚缺行内模板与部分独立题干转录。

## 当前结论

剑4–10共有28套考试、112个科目入口。目录当前开放 **112/112**，七册各16个入口均可练习。Listening、Reading 共2240个计分点均有参考答案。全站除暂留空的剑12外为 **256/272** 个入口可用。

所有开放数据仍为 `needs-review`、`verified: false`。这里的“可用”表示题面、题号、答案、正文和所需媒体达到网站练习门槛，不代表官方认证。

## Cambridge 4–8 原卷练习版本

- **2026-12-24 更新**：剑4–8的20套 Listening 已逐页转录为可直接作答的题面，不再以整页图片显示；整页图片收在“原卷图片（对照）”中。下一条的整页图片说明现只适用于 Reading。
- 20套 Listening 和20套 Reading 改用原PDF渲染的完整页面图片，保留题干、图表、地图、选项和原排版；不再显示 `Question N` 占位题面或其他试卷的选项。阅读文章与题目分别展示，可展开待校对文字做笔记。
- 根据原卷实际的 Passage 题号范围建立题目，覆盖每套 Q1–40；双栏答案页按列读取，保留真实原文和边界框。1600个参考答案完整，OCR错字和6个漏识别的罗马数字 `i` 已逐项修补。
- 录音稿按整册实际 Section 标记切分，保留跨套共享页面的内容；未给没有题号标记的文本虚构精确的题目引用。
- 支持三选、五选及答案顺序不限的文本填空；同一答案概念的两个不同写法不能重复得分。
- 20份 `validation-report.json` 均通过 **10/10** 个结构与来源完整性检查，包含PDF、图片及音频哈希、40个题号、答案存在、四段录音稿和选项可作答性。报告明确标记 `officialAccuracyVerified: false`，检查通过不代表逐字校订完成。
- 剑6第1套的源PDF页眉误将阅读末页写成 Writing、作文页写成 Speaking。现已按正文标记纠正为 Reading PDF 18–32、Writing 33–34、Speaking 35；剑5、剑6第1套口语各有4道 Part 1 题。

## Cambridge 9 修复结果

- 第1套 Listening PDF 2–8、Reading 9–23；第4套 Listening 73–80、Reading 81–94，四套 Speaking 均限定到实际单页。
- 四套 Listening 各40题、40个参考答案，校验均为 **17/17**；题目同时保留完整原卷图片，地图和热水器图题可直接对照。
- 四套 Reading 各3篇、40题、40个参考答案。重建双栏正文、居里夫人图文区域，修正末题被解析成说明的错误；默认显示原卷文章图片，校订文字可展开。
- 修复180度旋转PDF的区域OCR裁剪坐标；当前文字异常扫描为0，但不据此移除全部待复核标记。

## Cambridge 10 修复结果

- 修正页码映射根因：Test 2 Listening 实际为 PDF 28–35、Reading 为 36–48；Test 4 Listening 实际为 75–82、Reading 为 83–95。页码自动探测器也已修正，重新生成映射会得到同样边界。
- 四套 Listening 各40题均已按原卷转录题面，并按 PDF 146、148、150、152 校订全部答案；四份校验报告均为 **17/17**。
- Test 2、Test 4 的听力 OCR 缓存已按完整页段重建；四套 audioscript 均覆盖 Q1–40，选择题成组、证据页和边界框检查通过。
- 四套 Reading 各40题、40个答案完整，答案按 PDF 147、149、151、153 校订；不再使用 `reading-segmentation-fallback`。
- 12篇 Reading 标题已校正。6篇双栏正文按左右栏独立 OCR 后重建，避免逐行交叉；剑10文字异常扫描为 **0项**。
- Test 4 Speaking Part 1 补回漏识别的 `Tell me about anything you didn’t like at your school.`，目前4题完整。
- 剑10目录检查为 **16/16 available**。

## 校验与仍有的限制

- 浏览器回归覆盖原卷阅读图片、移动端宽度、剑4文本答案乱序保存与计分、剑8三选题及剑9填空控件，均通过。
- 剑9、10、11听力已修复继承其他试卷选项的错误，并附完整原卷图片；17项旧校验本身无法证明选项文字正确，新增浏览器用例验证了相关问题。
- 剑9–11的人工校订来源记录现保存真实缓存文字与明确标注的整页证据，不再把转录值冒充原始OCR、估算题目位置或生成固定数量的“低置信度已确认”记录。对应校验验证缓存哈希和原文一致性，不宣称题目级精确定位。
- 参考答案中仍有源PDF嵌入OCR直接读取的条目，仍需逐题人工签发。剑4–8的原卷图片练习版本不等于全部题干都已转录成可编辑文本。
- 原卷图像中本身存在的扫描污点、模糊和原始页眉错字仍保留；原PDF和音频未修改。

## 资源完整性

- 28套、112个科目 JSON 均存在并可解析。
- 7份源 PDF 路径与 SHA-256 匹配。
- 112个 MP3 均存在且非空，总大小 520,920,531 bytes。
- Writing、Speaking 和 Reading 已引用的图片资产均存在且哈希匹配。

## 可重复执行

```powershell
foreach ($b in @(8,7,6,5,4)) { python backend/scripts/import_legacy_source_papers.py --book $b }
python backend/scripts/generate_c9_curations.py
foreach ($t in 1..4) { python backend/scripts/import_cambridge_listening.py --book 9 --test $t }
python backend/scripts/generate_c10_curations.py
python backend/scripts/ocr_extractor.py --book 10 --test 2
python backend/scripts/ocr_extractor.py --book 10 --test 4
foreach ($t in 1..4) { python backend/scripts/import_cambridge_listening.py --book 10 --test $t }
foreach ($t in 1..4) { $ap = @(147,149,151,153)[$t-1]; python backend/scripts/import_cambridge_skills.py --page-map resources/page-maps/cambridge-10.json --test $t --skill reading --answer-page $ap }
python backend/scripts/import_cambridge_skills.py --page-map resources/page-maps/cambridge-10.json --test 4 --skill speaking
python backend/scripts/repair_cambridge_text_content.py
python backend/scripts/curation_source_evidence.py
python backend/scripts/audit_ocr_text.py --book 10
node tests/import-preview-browser.mjs
```

