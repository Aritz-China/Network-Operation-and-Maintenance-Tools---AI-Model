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
<img width="1641" height="1074" alt="image" src="https://github.com/user-attachments/assets/9406630c-f654-49e8-a879-76622ea14a65" />
<img width="1638" height="1076" alt="image" src="https://github.com/user-attachments/assets/b60c53e2-4350-4c06-97a5-ec0443405d5f" />
<img width="1639" height="1143" alt="image" src="https://github.com/user-attachments/assets/234e255a-4d44-4c86-a6a1-b62dbf2f4c86" />
<img width="1645" height="1075" alt="image" src="https://github.com/user-attachments/assets/8ca2b835-4739-4bb0-a77a-6187b4958d3a" />
<img width="1639" height="1071" alt="image" src="https://github.com/user-attachments/assets/f26217a0-0a03-452a-ac05-f5762ada22a0" />
<img width="1637" height="1070" alt="image" src="https://github.com/user-attachments/assets/6b236e88-ec7f-4916-87fb-da2f33e3d3a3" />
<img width="1639" height="1074" alt="image" src="https://github.com/user-attachments/assets/948af9d3-df13-4626-aed2-4a49c6a686fa" />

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

| 微信支付 |
![2523f9f0-9d6c-4729-8c75-b80def2bf2d4](https://github.com/user-attachments/assets/acbcbfc6-fad6-4dd4-8d35-97baec30f56a)

**你的每一次支持，都是我持续维护的动力！**

## 🌟 Star History

如果你喜欢这个项目，请点击右上角的 **⭐️ Star** 支持一下！这对我非常重要！

[![Star History Chart](https://api.star-history.com/svg?repos=Aritz-China/Network-Operation-and-Maintenance-Tools---AI-Model&type=Date)](https://star-history.com/#Aritz-China/Network-Operation-and-Maintenance-Tools---AI-Model&Date)

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！让我们一起把这个工具做得更好。

## 📄 许可证

本项目采用 [MIT 许可证](LICENSE)。
