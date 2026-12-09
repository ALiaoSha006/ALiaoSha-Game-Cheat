# ALiaoSha-Game-Cheat

一个简单的数值搜索与修改工具（memory value scanner），只保留最常用的功能：搜索数值、修改数值、保持数值，支持十六进制（hex）。

本项目为作者独立设计、独立编写的实现（independent implementation），源码开放，仅供学习与研究。

> **仅用于单机游戏（offline / single-player games）与个人学习用途。**

## 免责声明（Disclaimer）

本工具仅用于个人学习、单机游戏调试与软件逆向研究。请勿用于网络游戏（online games）、他人系统，或任何违反游戏用户协议、软件许可协议及当地法律法规的场景。使用本工具产生的任何后果（包括但不限于账号封禁、数据损失、法律纠纷）由使用者自行承担，作者不承担任何责任。

## 功能（Features）

- **进程选择（process selection）**：下拉框列出正在运行的程序，有窗口的程序排在前面，可选择是否显示后台进程。
- **数值搜索（value scanning）**：支持首次搜索 / 继续搜索 / 撤销搜索 / 清空结果；可勾选多种类型一起搜；支持对齐快扫（aligned scan）加速。
- **数值修改（value modification）**：选中结果填入新数值即可修改；表格显示"先前值"与"当前数值"便于对比；支持多选地址。
- **保持数值（freeze）**：把数值加入保持列表，按指定间隔（毫秒，ms）持续写回，可修改保持值或移除 / 清空。
- **十六进制（hex）**：输入和显示都可按十六进制处理；浮点类型在十六进制模式下显示原始字节（raw bytes）。
- **配置持久化**：主题与界面设置保存到 `theme.json`。

<p align="center">
  <img src=".Screenshot/001.png" width="800">
</p>

*上图为软件实际运行界面（software interface），仅用于说明界面布局与功能。*

<p align="center">
  <img src=".Screenshot/002.png" width="400">
</p>

## 使用方法（Usage）

1. 打开游戏，记住要改的数值（比如血量 100）。
2. 在 **① 选择目标进程**：下拉框里看图标找到游戏，选中；有窗口的程序排在前面，后台程序默认也会列出。
3. 在 **② 搜索数值**：点类型按钮勾选一种或多种类型（不确定类型时可以多勾几个），输入 `100`，点"首次搜索"。
4. 回到游戏让数值变化（比如受伤后变成 85），在软件里输入 `85`，点"继续搜索"。
5. 重复第 4 步，直到结果只剩几个；点错一步可用"撤销搜索"回到上一步的结果。
6. 在 **③ 搜索结果** 里选中一行，在"新数值"填想要的值，点"修改选中"。
   - 表格有"先前值"（搜索时的数值）和"当前数值"两列，方便对比。
   - 双击结果行会把当前数值填进"新数值"框，方便直接改。
   - 按住 Ctrl（控制键）可以多选地址。
   - 结果很多时表格只显示前 2000 个（避免卡死），但"继续搜索"会用全部结果筛选。
7. 想让数值一直不变：选中结果，点"加入保持"。在 **④ 保持数值** 里可双击"保持值"修改锁定值，或"移除保持 / 清空保持"。"保持间隔"可改刷新毫秒（ms）数。
8. 菜单"设置"里有两个选项："窗口置顶（always on top）"和"显示后台进程"。

### 类型怎么选（Value types）

| 情况 | 建议类型 |
| --- | --- |
| 血量、金币、道具数量等整数 | 4 字节（int） |
| 大数值整数（超过 20 亿） | 8 字节（long） |
| 坐标、速度等小数 | 单精度（float） |
| 精度更高的小数 | 双精度（double） |
| 状态、标志位（0~255） | 1 字节（byte） |

搜索不到时，可以换一个类型重新"首次搜索"。

## 源码与运行（Run from source）

需要 Python 3.10 及以上版本（Python 3.10+）。

```bash
pip install -r requirements.txt
python main.py
```

## 构建 exe（Build executable）

```bash
python build.py
```

生成的 exe 会放在本文件夹。logo 与主题文件也需和 exe 放在一起（打包时已内置一份，外部文件优先，方便换色）。

## 文件说明（Files）

| 文件 | 说明 |
| --- | --- |
| `main.py` | 主程序：进程枚举、内存读写、搜索线程、界面 |
| `theme.py` | 主题与资源路径 |
| `theme.json` | 界面配置 |
| `build.py` | PyInstaller 打包脚本 |
| `logo.png` / `about_logo.png` / `icon.ico` | 软件图标资源 |
| `.Screenshot/` | 软件界面截图 |
| `requirements.txt` | 依赖列表 |
| `LICENSE` | 本项目许可证（MIT） |

## 许可证（License）

本项目源码采用 **MIT License**（宽松开源许可证），详见 [LICENSE](LICENSE)。你可以自由使用、复制、修改、合并、发布、分发本软件，但必须保留版权声明和许可声明（copyright notice and permission notice）。

本项目为作者独立编写的实现，未使用第三方应用的源码或素材（no third-party application source code or assets are used）。界面截图均为本软件自身的运行效果。

软件按「原样」提供，不附带任何担保（warranty，质量保证）。

### 第三方依赖（Third-party dependencies）

本项目依赖以下第三方库，它们各自遵循自己的许可证，本项目仅作调用，未修改其源码。分发或商用时请遵守对应许可证：

| 组件 | 许可证 | 说明 |
| --- | --- | --- |
| PyQt5 | GPL v3 / 商业许可证（commercial license） | GUI 库，通过 pip 安装，不随本项目分发其源码 |
| NumPy | BSD-3-Clause | 数值计算库 |
| Pillow | HPND 许可证 | 图像处理库 |
| PyInstaller | GPL v2+ 加例外条款（with exception） | 打包工具，仅在开发时使用 |

> 说明：PyQt5 采用 GPL v3 或商业许可证。本项目以源码形式发布，用户信息见其官方文档；如需闭源商业分发，请自行评估是否改用 LGPL 授权的 PySide，或购买 PyQt 商业授权。

## 作者（Author）

ALiaoSha
