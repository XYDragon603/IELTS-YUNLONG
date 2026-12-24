# 剑10阅读正文校对（2026-10-29）

四套12篇阅读正文已完成一轮逐页图文对照，重建112个自然段，恢复10处副标题及2条脚注。题干、选项和参考答案保持不变；保留 `verified: false` 与 `needs-review`，仍需独立复核。当前改动在本机，未部署。

原卷 SHA-256：`89e1fc56bc89ab8c6a7262e60601e1b643cbaa8605b9526fbf9075c76e262980`。页码均为PDF页序。

段落边界辅助核对使用本地 `IELTS/【10】剑桥雅思真题精讲10.pdf` 的13、27、68、110、136、153页篇章结构表，SHA-256为 `07302c55711c602a57761907c2a92c0c6a8e94513a90510691f7ce4e1adfbe5a`。相关记录写入对应文章的 `textReview.boundaryCrossCheck`。

| Test | Passage 1 | Passage 2 | Passage 3 | 自然段数 |
| --- | --- | --- | --- | --- |
| 1 | 10–11页：Stepwells | 15–16页：European transport systems | 18–19页：The psychology of innovation | 12、9、11 |
| 2 | 37–38页：Tea and the Industrial Revolution | 40–41页：Gifted children and learning | 44–45页：Museums of fine art and their public | 7、6、11 |
| 3 | 60–61页：The Context, Meaning and Scope of Tourism | 63–64页：Autumn leaves | 67–68页：Beyond the blue horizon | 5、9、11 |
| 4 | 83–84页：The megafires of California | 87–88页：Second nature | 92–93页：When evolution runs backwards | 10、11、10 |

本轮核对正文文字、标题、副标题、自然段与脚注。原卷附图的版面复现、听力、音频全文和参考答案独立复核仍在后续范围内。

具体修复：

- 将原先整页挤在一起的正文重新分段，合并跨栏、跨页的同一自然段，移除页眉、页码、重复标题和混入正文的地图标签。
- Stepwells中Bundi介绍与Raniji Ki Baori具体描述在换栏处属于同一自然段，已合并。另对照本地精讲的篇章结构表确认12段；其余5篇无字母文章的段落总数也与相应结构表交叉核对。
- 恢复被《蒙娜丽莎》插图切断的句子，清除原OCR中混入的乱码，补齐“workshop apprentices”等原卷文字。
- 恢复 `CO₂`、`18km/h`、`Éfaté`、`El Niño / El Niños`、人物姓名、所有格及完整引号。逐词差异检查用于发现漏字和重复文字，再逐项回看原页。
- Second nature原卷的A、G、H节各有两个自然段。页面保留11个自然段，分节字母仍为A–H；后续自然段标记为同节延续，不重复插入字母。
- When evolution runs backwards中“In 1994”接在前一自然段内，跨92–93页的句子合并保留，不凭换行增加段落。
- 将Joseph Lister与photosynthesis两条原卷脚注保存在正文数据中并显示在文章末尾，保留正文中的星号引用。段落定位不将脚注误算为文章段落。
- 手机截图发现“文章／题目”按钮被压成竖排，调整为文字保持一行，并允许工具栏其他项目正常换行。

来源的特殊写法保留并记入 `textReview.sourceNotes`：

- 交通文章印作“1,113 billion tonnes”和“739 billion tonnes”，保留原卷数字与单位。
- 创新文章的麦片标语印有省略号及另一个句号，按原页保留。
- Lapita文章保留“harbors”“modeled”等原卷拼写。
- 野火文章印有“neighborhood – and canyon- hopping”。自动文字审计仍将“canyon- hopping”标为一处疑似断词；已目视确认属于原卷写法，不做推测性改写。

本地记录保留修改前的 `beforeFullTextReviewBlocks`、`beforeFullTextReviewTitle`，每篇保存正文SHA-256、来源PDF SHA-256及具体来源页。来源精度按页记录，未编造OCR置信度或精确字符坐标。单独重建正文及联合重建题面／正文均已验证：8份阅读与布局JSON逐字节不变，保证重复运行不覆盖已校对内容。

验证：77项JavaScript及79项Python测试通过，语法检查通过。浏览器逐篇核对112个正文块、10处副标题、2条脚注，验证全部12篇段落定位、390像素手机正文显示、切换按钮及160题填写／刷新／交卷／历史回看。剑11既有听读回归同时通过。题面填写当前参考答案得到的40/40用于验证控件与计分对应，答案仍待独立核对。

全库768个四科分屏及448个听读手机视图检查通过，0问题、0运行错误。5120个计分点行为检查无问题；850个活动图片引用均有效。文字审计保留上文已核实的1处原卷连字符写法。

本地构建更新为1705个文件，其中1420个资源文件、495.7 MiB。四套阅读数据及前端脚注／手机样式已核对进入构建。未上线。

同日已完成剑10听力题面与答案首轮对照，见 [听力校对记录](CAMBRIDGE_10_LISTENING_REVIEW_2026-10-29.md)。下一批按剑9至剑4推进。剑12继续留空。
