# Bingo 双人联机对战

两块随机棋盘，轮流叫号，**你叫的数字会点亮对方的棋盘**；谁先让对方棋盘连成 N 条线，谁获胜。
两人各用自己的手机/电脑打开，先打开的是玩家 A，后打开的是玩家 B，**各自只能看到自己的棋盘**。

- 零第三方依赖（纯 Python 标准库）
- 支持 3×3 ~ 7×7、获胜线数 1~6
- 轮询同步，无需 WebSocket
- 单文件服务端 + 单文件前端

---

## ⚠️ 关于 GitHub Pages

**GitHub Pages 只能托管静态文件，不能运行 Python 服务端。**
这个游戏需要服务端保存双方棋盘和回合状态，所以要用「GitHub 存代码 + Render 跑服务」的方式。

---

## 部署步骤（全网页操作，不用命令行）

### 第 1 步：把代码放到 GitHub

1. 打开 https://github.com/new
2. 仓库名填 `bingo-duel`，选择 **Public**，点 **Create repository**
3. 在仓库页面点 **uploading an existing file**
4. 把本文件夹里的 `server.py`、`index.html`、`requirements.txt`、`render.yaml`、`Dockerfile` 全部拖进去
5. 点 **Commit changes**

### 第 2 步：用 Render 部署（免费）

1. 打开 https://render.com ，用 **GitHub 账号登录**（免费，不用信用卡）
2. 点 **New +** → **Web Service**
3. 选择刚才的 `bingo-duel` 仓库 → **Connect**
4. 填写：
   - **Name**：`bingo-duel`（决定网址前缀）
   - **Region**：Singapore（离国内近一点）
   - **Runtime**：Python 3
   - **Build Command**：`pip install -r requirements.txt`
   - **Start Command**：`python server.py`
   - **Instance Type**：Free
5. 点 **Create Web Service**，等 1~2 分钟

部署完成后会得到：

```
https://bingo-duel.onrender.com
```

把网址发给朋友即可。**第一个人打开是 A，第二个人打开是 B。**

---

## 本地运行

```bash
python server.py
# 浏览器打开 http://127.0.0.1:8100
```

环境变量：

| 变量 | 默认值 | 说明 |
|---|---|---|
| `PORT` | 8100 | 监听端口（Render 会自动注入） |
| `BINGO_HOST` | 0.0.0.0 | 监听地址 |

---

## 免费额度的注意点

Render 免费实例**15 分钟无人访问会休眠**，下次打开需要等 30 秒左右唤醒。
游戏进行中有人访问就不会休眠，所以开一局时不会卡。

如果想彻底不睡，可以换 Railway / Fly.io（都有免费额度，配置见 `Dockerfile`），或升级 Render 付费实例。

---

## 文件说明

| 文件 | 作用 |
|---|---|
| `server.py` | 服务端：房间、回合、棋盘、胜负判定、HTTP 接口 |
| `index.html` | 前端：自己的棋盘、叫号、比分、设置 |
| `render.yaml` | Render 的一键部署描述（可选） |
| `Dockerfile` | 给 Railway / Fly.io / 自建服务器用 |
| `requirements.txt` | 空的，只为让平台识别为 Python 项目 |

---

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/` | 游戏页面 |
| GET | `/state?pid=xxx` | 该玩家的个人视角状态 |
| POST | `/join` | `{pid}`，分配 A/B |
| POST | `/action` | `{pid, type: call/restart/config, ...}` |
| GET | `/health` | 健康检查，返回当前人数 |

---

## 规则

1. 每位玩家的棋盘是 1 ~ N² 的随机排列，两人排列不同。
2. 轮流叫号，数字全局只能叫一次。
3. 你叫的数字，点亮**对方**棋盘上该数字所在的格子。
4. 谁先让对方棋盘连成 M 条线（横/竖/斜），谁获胜，比分 +1。
5. 每局结束点「再来一局」。

License: MIT
