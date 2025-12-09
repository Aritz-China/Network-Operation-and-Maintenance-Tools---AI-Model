# 🛠️ NetworkToolkit - 全能网络运维瑞士军刀

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

> **只有你想不到，没有它做不到！专为网络工程师打造的 All-in-One 运维神器。**

## 📖 简介

**NetworkToolkit** 是一款基于 Python 和 PyQt6 开发的现代化网络运维工具箱。它集成了网络工程师日常工作所需的 **15+ 核心功能**，从基础的 Ping/Telnet 测试，到高级的 Wireshark 级抓包分析，再到 **AI 驱动的配置核查** 和 **ENSP Pro 自动化**，致力于让运维工作更简单、更高效。

## ✨ 核心功能

### 🚀 基础运维
- **SSH/Telnet 终端**: 多标签页支持，一键连接，命令自动补全。
- **网络诊断**: Ping 测试、路由追踪 (Traceroute)、DNS 查询，可视化结果展示。
- **网络测速**: 一键测试上传/下载速度，支持多节点选择。

### 🛡️ 安全与审计
- **🤖 AI 配置核查**: **[亮点]** 利用本地/在线 LLM (大语言模型) 智能分析交换机/路由器配置，自动发现安全隐患并给出中文修复建议。
- **IP 扫描**: 快速扫描局域网存活主机，识别厂商 MAC 地址。
- **设备检测**: 扫描局域网内的摄像头、打印机等特定设备。

### 🔧 自动化与仿真
- **ENSP Pro**: **[独家]** 专为华为/华三模拟器设计的自动化配置生成器。
    - 支持 **华为/H3C** 双品牌语法自动切换。
    - 内置丰富的 ACL、VLAN、OSPF 模板。
    - 一键生成拓扑配置脚本，效率提升 10 倍！
- **智能配置**: 自动生成标准化网络设备配置脚本。

### 📊 监控与分析
- **本机监控**: **[新]** 实时带有 UI 界面的 CPU、内存、显卡状态仪表盘。
- **抓包分析**: 内置 Wireshark 核心功能的轻量级抓包工具，支持协议过滤和十六进制分析。

### 🧮 实用工具
- **网络计算**: 子网掩码计算器、带宽计算器。
- **网络传输**: 内置 TFTP/FTP 服务器，端口扫描。
- **知识库**: 本地化运维文档管理，支持全文检索。

## 📸 截图预览

*(在此处添加软件主界面截图)*

## 🛠️ 安装与运行

### 环境要求
- Windows 10/11
- Python 3.10+

### 快速开始

1. **克隆仓库**
   ```bash
   git clone https://github.com/Aritz-China/Network-Operation-and-Maintenance-Tools---AI-Model.git
   cd Network-Operation-and-Maintenance-Tools---AI-Model
   ```

2. **安装依赖**
   ```bash
   pip install -r requirements.txt
   ```

3. **运行程序**
   ```bash
   python main.py
   ```

## ☕️ 请我喝杯咖啡

代码不易，头发掉光。👴
如果这个工具帮你节省了时间，避免了加班，或者解决了棘手的故障，不妨请作者喝杯咖啡，支持我继续更新！

| 微信支付 | 支付宝 |
| :---: | :---: |
| *(在此处替换为你的微信收款码)* | *(在此处替换为你的支付宝收款码)* |

**你的每一次支持，都是我持续维护的动力！**

## 🌟 Star History

如果你喜欢这个项目，请点击右上角的 **⭐️ Star** 支持一下！这对我非常重要！

[![Star History Chart](https://api.star-history.com/svg?repos=Aritz-China/Network-Operation-and-Maintenance-Tools---AI-Model&type=Date)](https://star-history.com/#Aritz-China/Network-Operation-and-Maintenance-Tools---AI-Model&Date)

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！让我们一起把这个工具做得更好。

## 📄 许可证

本项目采用 [MIT 许可证](LICENSE)。
