# 科学计算器 · VECTOR SC-12

![preview](preview.png)

直接用新版 **Chrome / Edge** 打开 [CSS-Scientific-Calculator.html](https://mabbs.github.io/CSS-Scientific-Calculator/)。这个文件可以单独拷走，断网可用，不需要服务器、Python 或浏览器扩展。页面用 CSP 禁止脚本，仅使用 HTML 和 CSS；请保留浏览器的 CSS 动画功能。如果页面无法正常工作（例如在 Safari 中），可改用实验版 [VECTOR-WebKit.html](https://mabbs.github.io/CSS-Scientific-Calculator/VECTOR-WebKit.html)，它不使用 CSS 动画，需要支持相关特性的浏览器，如 Safari 27.3+ 或新版 Chrome / Edge。

- 用鼠标或触屏按键。试试 `2 + 3 × 4 =`（14），或在 DEG 下按 `sin 3 0 =`（0.5）。函数也可以后按，例如 `3 0 sin`。等号会补齐未闭合的括号。`2 (` 和 `2 π` 会自动补乘号。
- 按 `DEG / RAD` 切换角度与弧度。`2nd` 切到橙色标记的第二功能，使用后自动复位。例如 `5 2nd xʸ` 算出 5! = 120。负数可用 `±`。百分号单独使用时除以 100，加减时以左侧小计为基准，如 `200 + 10 % =` 得 220。
- `DEL` 逐位退格或撤回最近的操作，输错后可直接改；`AC` 清除当前算式。按等号后用运算符接着算，输入数字则开始新算式。`Ans` 取上次成功求值的结果。时钟键查看最近五条记录，点击记录载入其数值。`M+` / `M−` 将显示值加到存储器或从中扣除，`MR` 取出，`MC` 清空。刷新会清除全部状态。
- 屏幕显示 12 位数字，较大或较小的结果自动用科学计数法。支持实数运算、5 层括号、6 次结构性撤销和 0! 到 69!。连续幂按键依次作用；计算右结合的幂请加括号，例如 `2 ^ (3 ^ 2)`。计算使用浏览器浮点数和保护位，并非任意精度运算。
- WebKit 实验版右上角有物理电源开关，屏幕状态栏显示电量百分比与 4 格电池：满电可按键 64 次（AC、DEL 和面板操作也会耗电），剩余 16 次以内提示“低电量”，耗尽后提示“电量耗尽”，保留最后的显示并锁定键盘。按开关关机可熄灭屏幕，再按一次开机（耗尽时开关处显示复位键）会清空算式、历史、`Ans` 和存储器，并恢复 DEG 与满电。默认版没有电源开关。

**实现和验证**：默认版每次点击轮换三组 CSS 动画寄存器，CSS `if()`、`calc()` 及数学函数直接求值，七段液晶屏由 CSS 点亮。本仓库中 `surface.html` 是模板，`build.py` 只在构建时生成样式规则和按键标记，默认产物写到上一级目录的 `CSS-Scientific-Calculator.html`。加上 `--webkit` 会改为生成无动画的 WebKit 实验版 `VECTOR-WebKit.html`：隐藏的单选按钮按 64 步串联模拟按键日志（每次按键消耗一格电量），每个按键上的透明 label 选中下一步的 radio，电源开关与复位用原生表单重置实现，计算中先去除余数再相除以规避 WebKit 的 `round(down)` 舍入问题。以下命令在本目录运行；构建只需 Python 3.10+ 标准库。测试另需 Node.js、`playwright-core` 和 Chrome / Edge（或用 `BROWSER` 指定 Chromium 路径），在禁用页面脚本的情况下检查实际点亮的段码和触控操作；可选参数：`--tape` 用 Chromium 检查实验版（含电量与关机用例），`--webkit` 改用 WebKit（用 `WK_BIN` 指定可执行文件），`--panels`（需配合前两个参数）只跑从填充历史记录开始的后半段用例。测试代码不会进入成品。

```sh
python build.py
node test.cjs
python build.py --webkit
node test.cjs --tape
node test.cjs --webkit
```
