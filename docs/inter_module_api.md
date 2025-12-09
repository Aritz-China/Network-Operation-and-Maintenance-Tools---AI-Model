
## 4. 测试

项目包含完整的单元测试，覆盖各模块核心功能。

### 运行测试

在项目根目录下运行以下命令：

```bash
python -m unittest discover tests
```

### 测试范围

- `tests/test_calculator.py`: 子网计算逻辑测试
- `tests/test_camera_detect.py`: 摄像头识别逻辑测试 (Mock)
- `tests/test_tftp.py`: TFTP 协议解析与文件传输测试 (Mock)
- `tests/test_features.py`: 带宽计算、端口扫描、DNS、路由追踪测试 (Mock)
- `tests/test_integration.py`: 模块实例化与集成冒烟测试
