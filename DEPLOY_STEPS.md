# GitHub + Streamlit Community Cloud 部署步骤

## 1. 解压

把这个 ZIP 解压。你会看到：

- app.py
- skill_runtime.py
- requirements.txt
- SKILL.md
- LICENSE
- NOTICE.md
- README.md
- .gitignore
- .streamlit/config.toml

## 2. 上传 GitHub

进入你刚刚创建好的 GitHub 仓库。

点击：

Add file → Upload files

把解压后的文件拖进去。

注意：`.streamlit` 是一个文件夹。GitHub 网页上传文件夹有时不方便；
如果它没有成功上传也没关系，核心部署不依赖它。

最后填写 Commit message，例如：

Initial Streamlit Cloud version

点击 Commit changes。

## 3. 部署到 Streamlit Community Cloud

打开 Streamlit Community Cloud，登录并连接 GitHub。

点击：

Create app

选择你的仓库，然后填写：

- Repository：你的仓库
- Branch：main
- Main file path：app.py

打开 Advanced settings 时，Python 建议选 3.11。

点击 Deploy。

## 4. 手机打开

部署完成后会生成类似：

https://your-app-name.streamlit.app

这个网址可以直接用手机 Safari / Chrome 打开并收藏到桌面。

电脑关机也不影响网页，因为程序运行在 Streamlit Community Cloud。

## 5. 如果使用 iwencai

不要把 API Key 写进 GitHub。

可以先在网页左侧临时输入；如果以后需要长期保存，再使用 Streamlit Secrets。

## 6. Cloud 版限制

Cloud 版主动隐藏了 mootdx / 通达信 TCP 7709 功能。
其它 HTTP 功能仍按数据源实际可用性工作。

东方财富部分接口有反爬/风控，所以所有东财功能都是手动点击，不做后台高频轮询。

Community Cloud 本地磁盘不是长期数据库，因此“选股池快照”只适合作为临时会话数据。
