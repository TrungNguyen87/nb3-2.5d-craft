<p align="center"><img src="./docs/home/scene.webp" width="100%" alt="一个提着灯笼的手绘 Q 版小人沿着木板路走过小屋、粉色的树和水果摊，再走回来。天空、远山和小镇以不同的速度滑动"></p>

<h1 align="center">让一张静止的 Q 版画动起来。</h1>

<p align="center">给 AI 助手用的技能。拿一张 3D Q 版风格的画，让它走起来、变出立体感、走进一个 2.5D 小镇、换衣服、配上道具。原画从不重画。</p>

<p align="center"><a href="#三步开始"><b>三步开始</b></a> &nbsp;·&nbsp; <a href="#它能做什么">它能做什么</a> &nbsp;·&nbsp; <a href="#用样品试一试">试一试</a> &nbsp;·&nbsp; <a href="#样子怎么保持不变做到哪里为止">样子和限度</a> &nbsp;·&nbsp; <a href="#给-ai-助手看">给 AI 助手看</a> &nbsp;·&nbsp; <a href="./README.md">English</a></p>

---

## 它能做什么

| 你想要 | 技能 |
|---|---|
| 让一个人物或小生物动起来，或把它做成 3D 手办 | [`nb3-chibi-character-craft`](./SKILL.md) |
| 一个能走进去的地方，或会动的背景 | [`nb3-chibi-scene-craft`](./skills/nb3-chibi-scene-craft/SKILL.md) |
| 从一张画好的道具表里抠出道具，让它们动 | [`nb3-chibi-prop-craft`](./skills/nb3-chibi-prop-craft/SKILL.md) |
| 一个身体换各种装束：帽子、披风、法杖、盾牌 | [`nb3-chibi-paperdoll-craft`](./skills/nb3-chibi-paperdoll-craft/SKILL.md) |

这一页上的图，全部用本仓库里的[样品画](./samples)做成。

## 1. 人物

<p align="center"><img src="./docs/home/character.webp" width="100%" alt="四格：静止的原画，然后是同一个角色在走路、跳起、举起灯笼放出一圈星光"></p>

<p align="center">左边是原画。后面是同一张画在走、在跳、在施法。</p>

一张底色干净的图就够了。工具把它抠出来，像纸偶一样绑好骨架，挪动它自己的像素。

| | |
|---|---|
| **动作** | 待机、走、跑、小跳、高跳、挥手、施法、欢呼、鞠躬、吃惊、睡觉、漂浮、摇摆、发光呼吸、弹跳、旋转 |
| **像活的一样** | 眨眼、灯光、跳动的火焰、闪光点、Z 和 ! 符号 |
| **你会拿到** | 用来看的 WebP、GIF、APNG 或 MP4；给游戏用的精灵表和一个 JSON 文件；单张的帧 |
| **走路** | 画里是侧身就迈步走，正面对着你就左右摇着走 |

骨架是一个小文本文件：有哪些部件、每个绕哪里转、眼睛在哪、哪里发光。工具先猜一版，AI 助手再对着画出来的示意图改好。

→ [人物技能](./SKILL.md) · [骨架](./references/rigging.md) · [动作](./references/motion.md) · [出问题时](./references/troubleshooting.md)

## 2. 3D 手办

<p align="center"><img src="./docs/home/turntable.webp" width="70%" alt="两个样品角色左右微微转动：提灯笼的旅人和黄铜小机器人"></p>

同一张画，按深浅鼓起来。你会得到一个带贴图的模型（`.glb`）和一个网页，拖动就能转。

- 正面看就是你的画。
- 只经得起小角度转动，大约 30 度。查看器最多转到 40 度。
- 一张图没有真正的背面和侧面。模型是静止的，不会播放动作。

→ [一张画做 3D](./references/relief.md)

## 3. 场景

<p align="center"><img src="./docs/home/phones.webp" width="100%" alt="样品小镇的三张手机画面：和兔子邻居说话、刚接到一张明信片、在蘑菇屋下和小机器人说话"></p>

几层画，从远到近（天空、远山、小镇、木板路、前景叶子），拼成一个网页。

| | |
|---|---|
| **走** | 点一下木板，或按住屏幕上或键盘上的方向键 |
| **看** | 拖动天空；点 Center view 按钮回到角色 |
| **遇见** | 各有台词的邻居、一张飞来飞去的明信片、每个区域的名字 |
| **会动的** | 水、树、火焰、灯、烟、云、旗帜、风车、飘落的花瓣 |
| **运行** | 一个 `index.html`，直接打开就能用，宽窗口和手机竖屏都行 |

单独一张背景图也可以只让它动起来，存成 WebP、GIF 或 MP4。

→ [场景技能](./skills/nb3-chibi-scene-craft/SKILL.md) · [场景的全部设置](./skills/nb3-chibi-scene-craft/references/scene.md) · [会动的画](./skills/nb3-chibi-scene-craft/references/living.md)

## 4. 道具

<p align="center"><img src="./docs/home/props.webp" width="100%" alt="药水瓶上下漂浮、灯笼发光、蘑菇和宝箱弹跳、盆栽和路牌上的小鸟轻轻摆动"></p>

把很多东西画在一张图上。工具一个个抠出来，带着柔和的影子，记下它站立的点，再做成循环动画：弹跳、漂浮、摇摆、旋转或发光呼吸。单个道具也能做成 3D 模型。

上图里的灯光、摆动的叶子和小鸟，各写了几行骨架文件。弹跳和漂浮不需要。

→ [道具技能](./skills/nb3-chibi-prop-craft/SKILL.md) · [道具表和骨架文件](./skills/nb3-chibi-prop-craft/references/sheets.md)

## 5. 纸娃娃换装

<p align="center"><img src="./docs/home/outfits.webp" width="100%" alt="同一个 Q 版身体穿着五套装束走路：素身、巫师、旅人、卫兵、战斗法师"></p>

身体只画一次。帽子、披风、法杖、盾牌和衣服一件件单独画，填几个数字摆上去。每套装束都能做同样的动作。什么都不穿时，看到的就是身体原画。

→ [纸娃娃技能](./skills/nb3-chibi-paperdoll-craft/SKILL.md) · [衣柜文件](./skills/nb3-chibi-paperdoll-craft/references/wardrobe.md)

## 三步开始

**1. 装上。** 在 Claude Code 里，把本仓库加成插件市场：

```text
/plugin marketplace add TrungNguyen87/nb3-2.5d-craft
```

然后输入 `/plugin`，从列表里选。`nb3-chibi-character-craft` 一次带上四个技能；另外三个只带自己。

也可以直接复制文件夹。凡是能读 `SKILL.md` 文件夹的 AI 助手都行，把 `~/.claude/skills` 换成它的技能目录。

四个一起装：

```bash
git clone https://github.com/TrungNguyen87/nb3-2.5d-craft ~/.claude/skills/nb3-chibi-character-craft
```

```bash
cp -r ~/.claude/skills/nb3-chibi-character-craft/skills/nb3-chibi-* ~/.claude/skills/
```

第一条命令装好人物技能，另外三个就在它里面。第二条把它们各自列为独立技能。

只要一个：随便 clone 到哪里，复制它的文件夹。`skills/` 里的每个文件夹都能单独用。

```bash
git clone https://github.com/TrungNguyen87/nb3-2.5d-craft
```

```bash
mkdir -p ~/.claude/skills
```

```bash
cp -r nb3-2.5d-craft/skills/nb3-chibi-scene-craft ~/.claude/skills/
```

**2. 说出你想要的。** 附上你的图，比如：

> 用 nb3-chibi-character-craft，让这个角色能待机、走路和挥手。

> 用 nb3-chibi-scene-craft，先把样品小镇跑给我看，再照这张图的画风做一个海边村子。先告诉我要生几张图。

> 用 nb3-chibi-paperdoll-craft，照这张图的画风画一个素身体，再给它画一顶巫师帽和一根法杖。

**3. 看一眼，说哪里要改，再继续。** AI 助手先给你看抠图，再看画在图上的骨架，然后是动画。哪里不对就说。它改的是数字，不是画。

**需要什么：** 一个能在你电脑上运行程序的 AI 助手。Python 3.9 或更新版本，装好 numpy、scipy、Pillow。3D 查看器和小镇用浏览器打开。只有导出 MP4 才要 ffmpeg。只有要画新图时才用 Nano Banana 3（NB3）：助手自己调用，或者你在网页上生图，存到助手指定的位置。

## 用样品试一试

不用生图模型，不花钱。在同一个文件夹里依次运行（已经 clone 过就跳过第一条），结果都在 `try/` 里。

```bash
git clone https://github.com/TrungNguyen87/nb3-2.5d-craft
```

```bash
python3 -m pip install -r nb3-2.5d-craft/requirements.txt
```

让样品角色走起来，然后打开 `try/hero/walk.webp`：

```bash
python3 nb3-2.5d-craft/scripts/chibi.py animate nb3-2.5d-craft/samples/chibi/hero.png --clips idle,walk -o try/hero
```

做 3D 手办，然后打开 `try/hero3d/hero.html` 拖一拖：

```bash
python3 nb3-2.5d-craft/scripts/chibi.py relief nb3-2.5d-craft/samples/chibi/hero.png -o try/hero3d --turntable 30
```

生成小镇，然后打开 `try/lanternwick/index.html`：

```bash
python3 nb3-2.5d-craft/scripts/chibi.py scene build nb3-2.5d-craft/samples/scene/scene.json -o try/lanternwick
```

几套装束并排放在一张图里，看 `try/matrix.png`：

```bash
python3 nb3-2.5d-craft/scripts/chibi.py wardrobe matrix nb3-2.5d-craft/samples/wardrobe/wardrobe.json -o try/matrix.png
```

切开道具表，先看 `try/props/preview.png`，再让道具动起来，看 `try/props/anim/`：

```bash
python3 nb3-2.5d-craft/scripts/chibi.py sheets cut nb3-2.5d-craft/samples/props/sheet.png -o try/props --names potion,lantern,mushroom,chest,plant,signpost
```

```bash
python3 nb3-2.5d-craft/scripts/chibi.py sheets animate try/props --clips bounce,float --format webp
```

## 样子怎么保持不变，做到哪里为止

只有一条规则：**画好的画，绝不重画。**

1. **抠。** 把画从底色上取下来，地面的影子另外保存。
2. **绑。** 一个小 JSON 文件写明哪块是什么、绕哪里转、眼睛和灯在哪。
3. **动。** 代码把这些部件弯一弯、转一转。每一帧里的角色都是这张画自己的像素。
4. **静。** 不动的时候就是原画。`check` 命令会比对两者。

在四个样品角色上实测：静止时和抠出来的图一致（只有一个像素差 1 级，满级 255）。放回底色和影子上，又得到原文件：角色内部完全相同，空白底色处相差不超过 2 级，轮廓线上有少数像素有偏差，最大 12 级。这些是纯白底的干净图，属于最好处理的情况。

有些东西不是画里的：

| | |
|---|---|
| **代码画的** | 闭眼时的眼皮、光晕、闪光点、Z 和 ! 符号、飘落的花瓣 |
| **补出来的** | 原来被挡住的地方：手里会动的东西后面，或背景里被抬起的部分后面 |

做不到的地方：

| | |
|---|---|
| **只有一个视角** | 一张画没有背面。往反方向走时是镜像，灯笼会换到另一只手。 |
| **3D** | 只是给画加了深浅。正面准确，只经得起小角度转动。 |
| **走路** | 正面画的角色只能左右摇着走，迈不开步。 |
| **骨架** | 在手绘手办上，自动猜的第一版常常不对：整个头被当成帽子、找不到眼睛、高光被当成灯。需要改。 |
| **浅色配浅底** | 白底上的白头发可能抠错。用 `--keep` 和 `--open` 修，或者换有颜色的底重画。 |
| **新画的图** | NB3 参照你的画风画出的是一张新图，不是原来那张，可能走样。用之前先对比。 |
| **游戏** | 小镇网页只能走动，不是游戏：没有跳跃、碰撞和存档。 |

## 要花多少钱

工具免费，在你自己的电脑上运行。抠图、绑骨架、动画、3D、场景和换装都不花钱。只有 NB3 生的新图要付费，走你自己的账号。AI 助手必须先说要几张，等你点头。

| 要做的事 | 新图张数 |
|---|---|
| 让你现有的画动起来 | 0 |
| 一个新角色 | 1 张，每多一个视角加 1 张 |
| 一张道具表 | 1 |
| 一套纸娃娃 | 身体 1 张，每件东西 1 张 |
| 第一个可走动的小镇 | 8 张以上：5 层、2 个角色、1 张明信片 |

## 给 AI 助手看

**1. 选对技能，开始之前先把它的 `SKILL.md` 完整读完。**

| 用户想要 | 读这个 |
|---|---|
| 让一个角色动起来，或做成 3D 手办 | [`nb3-chibi-character-craft`](./SKILL.md) |
| 能走进去的地方，或会动的静态图 | [`nb3-chibi-scene-craft`](./skills/nb3-chibi-scene-craft/SKILL.md) |
| 从画好的道具表里取道具 | [`nb3-chibi-prop-craft`](./skills/nb3-chibi-prop-craft/SKILL.md) |
| 一个身体换衣服和装备 | [`nb3-chibi-paperdoll-craft`](./skills/nb3-chibi-paperdoll-craft/SKILL.md) |

**2. 每个技能都要守的规则**

- 已经画好的图，绝不重画。
- 生图模型只用来画新东西。先说要几张，等用户说好。
- 在用户项目里另开文件夹干活，绝不写进技能自己的文件夹。
- 每张抠图、示意图和动画都要自己看一遍。`check` 只会数像素。
- 没检查的地方要说出来。

## 从哪里来

这个仓库是从 [cayden970207](https://github.com/cayden970207) 的像素画技能改过来的。像素画版本仍在原项目 [nb3-pixel-craft](https://github.com/cayden970207/nb3-pixel-craft) 里，MIT 授权。想做像素风请去那里，并向原作者致谢。

## 测试

```bash
python3 -m unittest discover -s tests
```

在仓库根目录运行。不需要生图模型、密钥、网络和浏览器，一两分钟跑完。

`skills/` 里每个文件夹都带着自己那份 `kit/`、`scripts/` 和共用说明。改根目录里的文件，再同步过去：

```bash
python3 tools/sync_kit.py
```

工具包的工作原理，以及怎样加一个动作或一个技能：见[技术说明](./docs/TECHNICAL.md)（英文）。

## 授权

代码和文字是 MIT。`samples/` 里的样品画是 CC0，可随意使用。详见 [LICENSE](./LICENSE)。
