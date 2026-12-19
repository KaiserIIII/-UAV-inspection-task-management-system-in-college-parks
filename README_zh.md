# 校园无人机巡检任务管理系统

[English](README.md)

基于 Flask 与 GaussDB/openGauss 的巡检管理应用，覆盖设备分配、任务调度、巡检结果、异常跟进和维修审核。项目将无人机、电池、飞手与巡检区域组织为关系数据，并在任务创建时检查资源和时间冲突。

## 功能

- 仪表盘展示巡检任务、可用设备、已完成工作和待处理异常。
- 管理无人机、电池、飞手和巡检区域。
- 校验设备可用性、电池电量、飞手状态和任务时间冲突。
- 将巡检结果与异常、维修记录关联。
- 提供建表脚本、示例数据和验证查询。

## 本地运行

在仓库根目录执行：

```bash
cd uav_inspection_gaussdb
python -m venv .venv
```

激活虚拟环境后安装依赖：

```bash
python -m pip install -r requirements.txt
```

创建本地 `.env` 文件：

```dotenv
DB_HOST=127.0.0.1
DB_PORT=5432
DB_NAME=teaching
DB_USER=your_database_user
DB_PASSWORD=your_database_password
DB_SCHEMA=yy_uav
```

**仅在独立的测试数据库中初始化。建表脚本会删除并重建 `yy_uav` 下的同名表。** 请确认三个 SQL 文件指定的 schema 与 `DB_SCHEMA` 一致。未配置 `FLASK_SECRET_KEY` 时，应用会在启动时生成临时会话密钥。

在目标数据库依次执行 `sql/schema_gaussdb.sql` 和 `sql/seed_gaussdb.sql`，再用 `sql/test_queries.sql` 检查初始化结果。

```bash
python app.py
```

浏览器访问 <http://127.0.0.1:5000>。

## 测试调度逻辑

在仓库根目录执行 `python -m unittest discover -s tests -v`。测试使用内存 SQLite，覆盖资源冲突、相邻时段和重新启用任务，无需数据库凭据。

[调度代码](uav_inspection_gaussdb/scheduling.py)在同一事务中依次锁定无人机、电池和飞手，再查询活动任务。请使用 READ COMMITTED 隔离级别。内存测试不验证数据库行锁。验证并发时，可在独立的 PostgreSQL 或 GaussDB 测试库中用两个会话为同一电池同时提交时间重叠的任务，预期仅有一次成功。

## 实现

| 模块 | 技术与职责 |
| --- | --- |
| Web 应用 | Python、Flask、Jinja 模板 |
| 数据库访问 | psycopg2、python-dotenv |
| 数据模型 | 设备、人员、任务、巡检结果、异常与维修 |
| 调度约束 | 结束时间晚于开始时间；无人机与飞手可用；电池可用且电量不低于 30%；同一无人机、电池或飞手的活动任务不可重叠 |

应用入口见 [app.py](uav_inspection_gaussdb/app.py)，数据库定义见 [sql/](uav_inspection_gaussdb/sql/)。

## 项目状态

项目为数据库应用原型。生产部署需要补充密码哈希、CSRF 防护、权限校验、Flask 密钥配置和生产服务器。数据库凭据应保存在版本控制之外。

仓库尚未指定覆盖整个项目的许可证。
