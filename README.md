# Crypto Volatility Portal

2026 XAU 伦敦金 & 多资产波动率极值与 15m/5m/1m K 线穿透分析终端。

## 在 Google Colab 一键运行

点击下方按钮即可直接在 Google Colab 打开并运行本项目（无需记忆网址）：

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/c599485107-ship-it/crypto-volatility-portal/blob/main/colab_run.ipynb)

1. 打开后点击右上角 **连接 (Connect)**；
2. 点击代码格左侧 **▶** 运行；
3. 点击输出栏生成的网址即可打开实时门户。

### 或者新建空白 Colab 直接粘贴运行以下代码：

```python
# 1. 从你的 GitHub 拉取最新代码和 cache.db
!rm -rf crypto-volatility-portal
!git clone https://github.com/c599485107-ship-it/crypto-volatility-portal.git
%cd crypto-volatility-portal

# 2. 后台启动 8765 端口服务
import subprocess, time
from google.colab.output import eval_js

proc = subprocess.Popen(
    ["python3", "server.py"],
    stdout=open("server.log", "w"),
    stderr=subprocess.STDOUT,
)
time.sleep(2)

# 3. 生成 Colab 可直接点击的预览网址
url = eval_js("google.colab.kernel.proxyPort(8765)")
print("✅ 启动成功！点击下面链接打开门户：")
print(url)
```

---

## 本地运行（Windows）

- 启动服务：双击 `start_portal.bat`（或运行 `python server.py`），浏览器访问 `http://127.0.0.1:8765`
- 停止服务：双击 `stop_portal.bat`
