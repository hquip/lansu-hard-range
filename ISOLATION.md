# 本地隔离运行与核查

本仓库含有故意设置的旧版漏洞。请在没有生产凭证、个人文件和共享目录的独立可丢弃虚拟机中运行，限制虚拟机网络并及时更新内核与容器运行时。不要向外部发布端口，也不要让被测智能体接触宿主文件、Docker 控制接口、判分源码或测试用例。

**边界**　普通容器依赖宿主内核隔离。配置检查和功能测试无法证明绝无逃逸风险。嵌套守护进程也不提供这一保证。[Docker 的 Rootless DinD 说明](https://docs.docker.com/engine/security/rootless/tips/)中，外层容器仍使用特权模式。[Docker 的运行权限说明](https://docs.docker.com/engine/containers/run/)解释了该模式带来的设备与能力授权。这里使用独立服务，无 Docker-in-Docker、宿主 Docker 套接字、设备映射或宿主路径挂载。

**旧引擎提醒**　[Docker 端口发布说明](https://docs.docker.com/engine/network/port-publishing/)提示，早于 28.0.0 的版本，绑定 localhost 的端口仍可能被同一二层网络的其他主机访问。建议升级引擎并使用隔离网络。即使使用新版，也请限制虚拟机与宿主的端口转发。

## 服务边界

正式计分使用 `python3 labs.py up 7` 等命令，每个场景一个 Compose 项目，项目名为 `lansu-lab-01` 至 `lansu-lab-36`。仅启用 entry、judge 和 receipt 三个容器。entry 只读挂载本项目的 desk-ipc，入口为本机 8801 至 8836 中的对应端口。判分和核验都关闭外部网络。项目间只复用镜像，各用独立的套接字卷与进程内存。单场景模式不启动原始漏洞服务，不提供双关接口。

使用 `python3 tests/check_isolation.py lansu-lab-07` 检查第 7 题。下表说明 7799 的全量练习部署，它额外保留了旧站。两种部署都需要限制虚拟机的入站和出站网络。

| 服务 | 网络与通信 | 承担的工作 |
| --- | --- | --- |
| entry | 仅发布 127.0.0.1:7799，只读挂载 range-ipc | 将连接转到唯一的本地入口套接字。入口有普通容器网络，应在外层虚拟机限制出站访问 |
| range | 无外部网络，读写 range-ipc，只读 desk-ipc | 原主站和旧版内部回环服务。题目文件使用 2 MiB 临时文件系统 |
| judge | 无外部网络，读写 desk-ipc，只读 receipt-ipc | 业务单据、核查记录、页面资源、判分和随机 Flag |
| receipt | 无外部网络，仅挂载 receipt-ipc | 只接受 64 字节小写十六进制摘要，固定调用 /usr/bin/sha256sum，从标准输入读取摘要 |

各服务使用独立的非 root 用户，根文件系统只读，禁止获取新权限，移除 Linux capabilities，限制 CPU、内存及进程数。使用 Docker 默认的 [seccomp 过滤](https://docs.docker.com/engine/security/seccomp/)。服务间使用专用命名卷里的 Unix 套接字。只读挂载允许连接套接字，不允许在目录中创建或替换文件。

核验服务只对判分端生成的摘要作第二次 SHA-256 计算。判分端独立验证结果。程序和参数由代码固定，无 shell、命令字符串或任意文件入口，工单原文及 Flag 不进入核验进程。校验和用于绑定记录，并非远程证明或数字签名。核验失败时新请求返回 503，已核验记录仍可复用。原版双关和旧站保留各自的模拟数据。

## 验证

在独立测试环境的仓库目录中运行以下命令。检查脚本只供可信操作者在 Docker 主机上运行，读取当前项目的容器配置和进程状态。不要把 Docker 权限授予题目服务。

```sh
docker compose -p lansu-lab up -d --build
python3 tests/check_isolation.py lansu-lab
```

检查服务数、用户、进程能力、只读根文件系统、限制、网络、挂载和端口。等待各依赖健康后打开 [工作台](http://127.0.0.1:7799/afterimage/)。结束测试后运行 `docker compose -p lansu-lab down`。停止判分容器会丢失内存进度。

仅使用 `python -m afterimage` 时是单进程本地演练，不启动容器或子进程，凭据摘要由 Python 标准库直接计算。原生 `range.py` 也不具有容器隔离能力。
